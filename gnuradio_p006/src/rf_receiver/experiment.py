"""Generate test captures, blindly analyze IQ files, and run the project protocol."""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import sys
import time
from statistics import mean, stdev
from typing import Any

import numpy as np

from .blind_receiver import AnalysisResult, analyze_iq
from .iqio import load_iq, write_iq_npz
from .metrics import evaluate_blind_trial, wilson_interval
from .blind_receiver import scan_sources
from .modulation import SUPPORTED_MODULATIONS
from .synthetic import SyntheticConfig, generate_record, save_record


DEFAULT_SNR_DB = [float(value) for value in range(-15, 28, 3)]
CLASSIFIERS = ("constellation", "glrt", "svm")


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.generic):
        return _json_safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _write_analysis_plot(path: Path, result: AnalysisResult, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    frequency = np.asarray(result.scan_frequencies_hz, dtype=np.float64)
    psd_db = np.asarray(result.scan_psd_db, dtype=np.float64)
    figure, axis = plt.subplots(figsize=(10, 4.5), constrained_layout=True)
    axis.plot(frequency / 1e6, psd_db, linewidth=0.8)
    for index, source in enumerate(result.sources, start=1):
        axis.axvline(source.carrier_offset_hz / 1e6, linestyle="--", linewidth=1.0, label=f"source {index}")
    axis.set_xlabel("Complex-baseband frequency (MHz)")
    axis.set_ylabel("PSD (dB/Hz)")
    axis.set_title(title)
    axis.grid(True, alpha=0.25)
    if result.sources:
        axis.legend()
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=160)
    plt.close(figure)


def _summary_rows(rows: list[dict[str, Any]], group_keys: tuple[str, ...]) -> list[dict[str, Any]]:
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(tuple(row[key] for key in group_keys), []).append(row)
    summaries: list[dict[str, Any]] = []
    metric_keys = (
        "source_count_abs_error",
        "source_count_exact",
        "modulation_accuracy",
        "modulation_macro_f1",
        "carrier_rmse_hz",
        "bandwidth_rmse_hz",
        "nmse",
        "processing_time_s",
    )
    def sort_value(value: Any) -> float | str:
        return float(value) if isinstance(value, (int, float, np.number)) else str(value)

    for group, members in sorted(grouped.items(), key=lambda item: tuple(sort_value(value) for value in item[0])):
        summary: dict[str, Any] = {key: value for key, value in zip(group_keys, group)}
        summary["trials"] = len(members)
        for metric in metric_keys:
            values = [float(row[metric]) for row in members if row.get(metric) is not None and math.isfinite(float(row[metric]))]
            if not values:
                summary[f"{metric}_mean"] = None
                summary[f"{metric}_ci_low"] = None
                summary[f"{metric}_ci_high"] = None
                continue
            average = mean(values)
            margin = 1.96 * stdev(values) / math.sqrt(len(values)) if len(values) > 1 else 0.0
            summary[f"{metric}_mean"] = average
            bounded_rate = metric in ("source_count_exact", "modulation_accuracy", "modulation_macro_f1")
            nonnegative = metric in ("source_count_abs_error", "carrier_rmse_hz", "bandwidth_rmse_hz", "nmse", "processing_time_s")
            summary[f"{metric}_ci_low"] = max(0.0, average - margin) if bounded_rate or nonnegative else average - margin
            summary[f"{metric}_ci_high"] = min(1.0, average + margin) if bounded_rate else average + margin
        successes = sum(int(float(row["source_count_exact"])) for row in members)
        low, high = wilson_interval(successes, len(members))
        summary["source_count_exact_ci_low"] = low
        summary["source_count_exact_ci_high"] = high
        summaries.append(summary)
    return summaries


def _one_trial(
    config: SyntheticConfig,
    classifiers: tuple[str, ...],
    snr_db: float,
    trial_index: int,
    peak_threshold_db: float,
    modulations: list[str],
) -> tuple[list[dict[str, Any]], np.ndarray, AnalysisResult | None]:
    samples, truth = generate_record(config, modulations)
    records: list[dict[str, Any]] = []
    representative: AnalysisResult | None = None
    for classifier in classifiers:
        started = time.perf_counter()
        result = analyze_iq(
            samples, config.sample_rate_hz, config.samples_per_symbol, classifier, peak_threshold_db
        )
        elapsed = time.perf_counter() - started
        metrics = evaluate_blind_trial(result, truth, elapsed)
        records.append(
            {
                "snr_db": float(snr_db),
                "trial": int(trial_index + 1),
                "seed": int(config.seed),
                "source_count_configured": int(config.source_count),
                "modulations_true": "+".join(modulations),
                "interference_band": int(config.interference_band),
                "interference_to_signal_db": float(config.interference_to_signal_db),
                "peak_threshold_db": float(peak_threshold_db),
                "classifier": classifier,
                **metrics,
            }
        )
        if representative is None and classifier == "constellation":
            representative = result
    return records, samples, representative


def tune_peak_threshold(
    seed: int = 5_000_007,
    trials: int = 30,
    sample_rate_hz: float = 4_000_000.0,
    samples_per_symbol: int = 32,
    symbol_count: int = 2_048,
) -> tuple[float, list[dict[str, Any]], list[dict[str, Any]]]:
    """Tune the PSD peak threshold on a calibration seed family only.

    The explicit objective is mean absolute source-count error. Test-sweep seeds
    use a disjoint range, so this calibration does not inspect test captures.
    """
    if trials < 1:
        raise ValueError("calibration trials must be at least one")
    candidates = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0)
    rows: list[dict[str, Any]] = []
    errors_by_threshold: dict[float, list[float]] = {value: [] for value in candidates}
    snr_values = (-6.0, 0.0, 6.0, 12.0, 18.0)
    for trial_index in range(trials):
        config = SyntheticConfig(
            sample_rate_hz=sample_rate_hz,
            samples_per_symbol=samples_per_symbol,
            symbol_count=symbol_count,
            source_count=1 + trial_index % 5,
            snr_db=snr_values[trial_index % len(snr_values)],
            seed=seed + trial_index * 997,
            interference_band=trial_index % 3,
        )
        samples, truth = generate_record(config)
        for threshold in candidates:
            detections, _, _ = scan_sources(
                samples, sample_rate_hz, samples_per_symbol, peak_excess_db=threshold
            )
            error = abs(len(truth["sources"]) - len(detections))
            errors_by_threshold[threshold].append(float(error))
            rows.append({
                "seed": config.seed,
                "trial": trial_index + 1,
                "snr_db": config.snr_db,
                "source_count_true": config.source_count,
                "peak_threshold_db": threshold,
                "source_count_estimated": len(detections),
                "source_count_abs_error": error,
            })
    summaries = [
        {
            "peak_threshold_db": threshold,
            "source_count_mae": mean(errors),
            "calibration_trials": len(errors),
            "objective": "mean absolute source-count error",
        }
        for threshold, errors in errors_by_threshold.items()
    ]
    best = min(summaries, key=lambda row: (float(row["source_count_mae"]), -float(row["peak_threshold_db"])))
    for row in summaries:
        row["selected"] = float(row["peak_threshold_db"]) == float(best["peak_threshold_db"])
    return float(best["peak_threshold_db"]), summaries, rows


def run_sweep(
    snr_values: list[float] | None = None,
    trials: int = 30,
    seed: int = 7,
    output_directory: Path = Path("results"),
    symbol_count: int = 4_096,
    classifiers: tuple[str, ...] = CLASSIFIERS,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Run the independent multi-source SNR/classifier comparison sweep."""
    if trials < 1:
        raise ValueError("trials must be at least one")
    if not classifiers or any(method not in CLASSIFIERS for method in classifiers):
        raise ValueError(f"classifiers must be selected from {CLASSIFIERS}")
    snr_values = list(DEFAULT_SNR_DB if snr_values is None else snr_values)
    output_directory.mkdir(parents=True, exist_ok=True)
    peak_threshold_db, calibration_summary, calibration_rows = tune_peak_threshold(
        seed=seed + 9_000_000, trials=max(5, min(30, trials)), symbol_count=min(symbol_count, 2_048)
    )
    _write_csv(output_directory / "threshold_calibration.csv", calibration_rows)
    _write_csv(output_directory / "threshold_calibration_summary.csv", calibration_summary)
    with (output_directory / "threshold_calibration.json").open("w", encoding="utf-8") as file:
        json.dump(
            _json_safe({
                "selected_peak_threshold_db": peak_threshold_db,
                "objective": "mean absolute source-count error",
                "calibration_trials": max(5, min(30, trials)),
                "seed_start": seed + 9_000_000,
                "summary": calibration_summary,
            }),
            file,
            indent=2,
            allow_nan=False,
        )
    records: list[dict[str, Any]] = []
    representative: AnalysisResult | None = None
    representative_samples: np.ndarray | None = None

    for snr_index, snr_db in enumerate(snr_values):
        for trial_index in range(trials):
            trial_seed = seed + snr_index * 100_000 + trial_index * 1_009
            source_count = 1 + ((snr_index * trials + trial_index) % 5)
            config = SyntheticConfig(
                source_count=source_count,
                snr_db=float(snr_db),
                seed=trial_seed,
                symbol_count=symbol_count,
                interference_band=(snr_index + trial_index) % 3,
                include_interference=True,
            )
            trial_modulations = [
                SUPPORTED_MODULATIONS[(snr_index + trial_index + source_index) % len(SUPPORTED_MODULATIONS)]
                for source_index in range(source_count)
            ]
            trial_records, samples, result = _one_trial(
                config, classifiers, float(snr_db), trial_index, peak_threshold_db, trial_modulations
            )
            records.extend(trial_records)
            if representative is None and result is not None:
                representative, representative_samples = result, samples

    summaries = _summary_rows(records, ("snr_db", "classifier"))
    source_count_summaries = _summary_rows(
        records, ("snr_db", "classifier", "source_count_configured")
    )
    _write_csv(output_directory / "trial_metrics.csv", records)
    _write_csv(output_directory / "summary.csv", summaries)
    _write_csv(output_directory / "summary_by_source_count.csv", source_count_summaries)
    payload = {
        "protocol": {
            "snr_db": snr_values,
            "trials_per_snr": trials,
            "classifiers": classifiers,
            "source_count_cycle": [1, 2, 3, 4, 5],
            "symbol_count": symbol_count,
            "peak_threshold_db": peak_threshold_db,
            "threshold_calibration_seed": seed + 9_000_000,
            "threshold_calibration_objective": "mean absolute source-count error",
            "base_seed": seed,
            "independent_test_seed_rule": "base + snr_index*100000 + trial_index*1009",
            "receiver_inputs": ["IQ samples", "sample rate", "samples per symbol", "classifier name"],
        },
        "summary": summaries,
        "trials": records,
    }
    with (output_directory / "metrics.json").open("w", encoding="utf-8") as file:
        json.dump(_json_safe(payload), file, indent=2, allow_nan=False)
    if representative is not None:
        _write_analysis_plot(output_directory / "spectrum.png", representative, "Representative blind IQ spectral scan")
    if representative_samples is not None:
        write_iq_npz(output_directory / "representative_iq.npz", representative_samples, 4_000_000.0)
        with (output_directory / "representative_iq.csv").open("w", encoding="utf-8", newline="") as file:
            file.write("i,q\n")
            for sample in representative_samples:
                file.write(f"{sample.real:.9g},{sample.imag:.9g}\n")
    _write_comparison_plots(output_directory, summaries)
    _write_block_diagram(output_directory / "architecture.png")
    return records, summaries


def _write_block_diagram(path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

    labels = [
        "Synthetic IQ file\nsamples + known Fs",
        "Welch PSD\nsource count + peak list",
        "Source fitting\ncarrier, width, timing, CFO",
        "Classify / demod\nconstellation, GLRT, or SVM",
        "Results\nmetrics, plots, intervals",
    ]
    figure, axis = plt.subplots(figsize=(15, 3.8), constrained_layout=True)
    axis.set_xlim(0, 15)
    axis.set_ylim(0, 3.8)
    axis.axis("off")
    positions = [0.25, 3.25, 6.25, 9.25, 12.25]
    for index, (x_position, label) in enumerate(zip(positions, labels)):
        box = FancyBboxPatch(
            (x_position, 1.15), 2.45, 1.35,
            boxstyle="round,pad=0.08", linewidth=1.2,
            edgecolor="#2b6685", facecolor="#e8f2f7",
        )
        axis.add_patch(box)
        axis.text(x_position + 1.225, 1.825, label, ha="center", va="center", fontsize=8.5)
        if index < len(positions) - 1:
            axis.add_patch(FancyArrowPatch(
                (x_position + 2.50, 1.825), (positions[index + 1] - 0.10, 1.825),
                arrowstyle="-|>", mutation_scale=13, linewidth=1.1, color="#34576b",
            ))
    axis.text(7.5, 3.20, "P006: blind multi-source synthetic-IQ analysis pipeline", ha="center", fontsize=13, weight="bold")
    axis.text(7.5, 0.48, "Receiver input excludes source labels, transmitted bits, and preamble knowledge", ha="center", fontsize=9)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=160)
    plt.close(figure)


def _write_comparison_plots(output_directory: Path, summaries: list[dict[str, Any]]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if not summaries:
        return
    figure, axes = plt.subplots(1, 2, figsize=(11, 4.2), constrained_layout=True)
    for classifier in CLASSIFIERS:
        rows = [row for row in summaries if row["classifier"] == classifier]
        if not rows:
            continue
        snr = [float(row["snr_db"]) for row in rows]
        f1 = [float(row["modulation_macro_f1_mean"]) for row in rows]
        count_rate = [float(row["source_count_exact_mean"]) for row in rows]
        axes[0].plot(snr, f1, marker="o", label=classifier)
        axes[1].plot(snr, count_rate, marker="o", label=classifier)
    axes[0].set_title("Modulation classification macro-F1")
    axes[0].set_ylabel("Macro-F1")
    axes[0].set_ylim(0.0, 1.05)
    axes[1].set_title("Exact source-count rate")
    axes[1].set_ylabel("Rate")
    axes[1].set_ylim(0.0, 1.05)
    for axis in axes:
        axis.set_xlabel("SNR (dB)")
        axis.grid(True, alpha=0.25)
        axis.legend()
    figure.savefig(output_directory / "method_comparison.png", dpi=160)
    plt.close(figure)


def run_sensitivity(
    trials: int = 10,
    seed: int = 91_000,
    output_directory: Path = Path("results/sensitivity"),
    classifier: str = "constellation",
) -> list[dict[str, Any]]:
    """Vary five design parameters one at a time around a fixed baseline."""
    if trials < 1:
        raise ValueError("trials must be at least one")
    if classifier not in CLASSIFIERS:
        raise ValueError(f"classifier must be one of {CLASSIFIERS}")
    baseline = SyntheticConfig(source_count=3, snr_db=9.0, seed=seed, symbol_count=4_096)
    peak_threshold_db, calibration_summary, calibration_rows = tune_peak_threshold(
        seed=seed + 9_000_000, trials=max(5, min(30, trials)), symbol_count=2_048
    )
    cases: list[tuple[str, float, dict[str, Any]]] = []
    cases.extend(("snr_db", value, {"snr_db": value}) for value in (-12, -6, 0, 6, 12, 18))
    cases.extend(("source_count", float(value), {"source_count": value}) for value in range(1, 6))
    cases.extend(("interference_to_signal_db", value, {"interference_to_signal_db": value}) for value in (-18, -12, -6, 0))
    cases.extend(("samples_per_symbol", float(value), {"samples_per_symbol": value}) for value in (16, 24, 32, 40))
    cases.extend(("symbol_count", float(value), {"symbol_count": value}) for value in (512, 1_024, 2_048, 4_096))

    rows: list[dict[str, Any]] = []
    for case_index, (parameter, value, updates) in enumerate(cases):
        for trial_index in range(trials):
            settings = {
                "sample_rate_hz": baseline.sample_rate_hz,
                "samples_per_symbol": baseline.samples_per_symbol,
                "symbol_count": baseline.symbol_count,
                "source_count": baseline.source_count,
                "snr_db": baseline.snr_db,
                "seed": seed + trial_index * 997,
                "interference_band": trial_index % 3,
                "interference_to_signal_db": baseline.interference_to_signal_db,
                "include_interference": True,
            }
            settings.update(updates)
            config = SyntheticConfig(**settings)
            samples, truth = generate_record(config)
            started = time.perf_counter()
            result = analyze_iq(
                samples, config.sample_rate_hz, config.samples_per_symbol, classifier, peak_threshold_db
            )
            metrics = evaluate_blind_trial(result, truth, time.perf_counter() - started)
            rows.append({"parameter": parameter, "value": value, "trial": trial_index + 1, "seed": config.seed, "classifier": classifier, "peak_threshold_db": peak_threshold_db, **metrics})
    summaries = _summary_rows(rows, ("parameter", "value", "classifier"))
    output_directory.mkdir(parents=True, exist_ok=True)
    _write_csv(output_directory / "sensitivity_trials.csv", rows)
    _write_csv(output_directory / "sensitivity_summary.csv", summaries)
    _write_csv(output_directory / "threshold_calibration.csv", calibration_rows)
    _write_csv(output_directory / "threshold_calibration_summary.csv", calibration_summary)
    return summaries


def analyze_file(
    input_path: Path,
    output_directory: Path,
    sample_rate_hz: float | None,
    samples_per_symbol: int,
    classifier: str,
    peak_threshold_db: float = 3.0,
) -> dict[str, object]:
    record = load_iq(input_path, sample_rate_hz)
    started = time.perf_counter()
    result = analyze_iq(
        record.samples, record.sample_rate_hz, samples_per_symbol, classifier, peak_threshold_db
    )
    elapsed = time.perf_counter() - started
    payload: dict[str, object] = {
        "input_file": str(record.source_path),
        "sample_rate_hz": record.sample_rate_hz,
        "processing_time_s": elapsed,
        "assumptions": {
            "samples_per_symbol": samples_per_symbol,
            "peak_threshold_db": peak_threshold_db,
            "complex_baseband": True,
            "known_preamble": False,
            "absolute_RF_carrier": "not identifiable from baseband IQ without center-frequency metadata",
        },
        "analysis": result.to_dict(),
    }
    output_directory.mkdir(parents=True, exist_ok=True)
    with (output_directory / "analysis.json").open("w", encoding="utf-8") as file:
        json.dump(_json_safe(payload), file, indent=2, allow_nan=False)
    _write_analysis_plot(output_directory / "spectrum.png", result, f"Blind scan: {record.source_path.name}")
    return payload


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser("generate", help="create a synthetic multi-source IQ file")
    generate.add_argument("--output", type=Path, default=Path("results/synthetic/capture.npz"))
    generate.add_argument("--sources", type=int, default=3)
    generate.add_argument("--snr-db", type=float, default=12.0)
    generate.add_argument("--seed", type=int, default=7)
    generate.add_argument("--symbols", type=int, default=4_096)
    generate.add_argument("--interference-band", type=int, choices=(0, 1, 2), default=1)
    generate.add_argument("--interference-db", type=float, default=-15.0)
    generate.add_argument("--modulations", nargs="+", choices=SUPPORTED_MODULATIONS)
    generate.add_argument("--csv", action="store_true", help="also write raw I/Q CSV")

    analyze = subparsers.add_parser("analyze", help="analyze an IQ file without transmitter labels")
    analyze.add_argument("input", type=Path)
    analyze.add_argument("--sample-rate-hz", type=float)
    analyze.add_argument("--samples-per-symbol", type=int, default=32)
    analyze.add_argument("--classifier", choices=CLASSIFIERS, default="constellation")
    analyze.add_argument("--peak-threshold-db", type=float, default=3.0)
    analyze.add_argument("--output", type=Path, default=Path("results/analysis"))

    sweep = subparsers.add_parser("sweep", help="run the common 15-point/30-trial protocol")
    sweep.add_argument("--snr-db", nargs="+", type=float, default=DEFAULT_SNR_DB)
    sweep.add_argument("--trials", type=int, default=30)
    sweep.add_argument("--seed", type=int, default=7)
    sweep.add_argument("--symbols", type=int, default=4_096)
    sweep.add_argument("--output", type=Path, default=Path("results"))
    sweep.add_argument("--classifiers", nargs="+", choices=CLASSIFIERS, default=list(CLASSIFIERS))

    sensitivity = subparsers.add_parser("sensitivity", help="run one-factor-at-a-time sensitivity tests")
    sensitivity.add_argument("--trials", type=int, default=10)
    sensitivity.add_argument("--seed", type=int, default=91_000)
    sensitivity.add_argument("--classifier", choices=CLASSIFIERS, default="constellation")
    sensitivity.add_argument("--output", type=Path, default=Path("results/sensitivity"))
    return parser


def main() -> None:
    arguments = sys.argv[1:]
    if not arguments:
        arguments = ["sweep"]
    elif arguments[0].startswith("-"):
        arguments = ["sweep", *arguments]
    args = _build_parser().parse_args(arguments)
    if args.command == "generate":
        if args.modulations and len(args.modulations) != args.sources:
            raise SystemExit("--modulations must provide exactly one value per source")
        config = SyntheticConfig(
            source_count=args.sources,
            snr_db=args.snr_db,
            seed=args.seed,
            symbol_count=args.symbols,
            interference_band=args.interference_band,
            interference_to_signal_db=args.interference_db,
            include_interference=args.interference_db > -100.0,
        )
        truth = save_record(args.output, config, args.modulations, args.csv)
        print(f"Wrote {args.output} with {truth['source_count']} sources and sample rate {config.sample_rate_hz:g} Hz")
    elif args.command == "analyze":
        output = analyze_file(
            args.input, args.output, args.sample_rate_hz, args.samples_per_symbol,
            args.classifier, args.peak_threshold_db
        )
        analysis = output["analysis"]
        print(f"Detected {analysis['source_count']} source(s); results: {args.output / 'analysis.json'}")
        for index, source in enumerate(analysis["sources"], start=1):
            print(f"{index}: {source['modulation']} at {source['carrier_offset_hz']:.1f} Hz, 3-dB bandwidth {source['bandwidth_3db_hz']:.1f} Hz")
    elif args.command == "sweep":
        records, summaries = run_sweep(args.snr_db, args.trials, args.seed, args.output, args.symbols, tuple(args.classifiers))
        print(f"Wrote {len(records)} trial/method rows and {len(summaries)} summary rows to {args.output}")
    elif args.command == "sensitivity":
        summaries = run_sensitivity(args.trials, args.seed, args.output, args.classifier)
        print(f"Wrote one-factor sensitivity results for {len(summaries)} parameter/value combinations to {args.output}")


if __name__ == "__main__":
    main()
