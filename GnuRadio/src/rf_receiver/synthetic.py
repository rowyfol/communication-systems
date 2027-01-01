"""Multi-source synthetic IQ generation for calibration and independent tests.

Generated files are an oracle-free input to the receiver: ``blind_receiver``
only receives IQ samples, sample rate, and the declared symbol-clock setting.
The optional truth record is consumed only by experiment scoring.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path

import numpy as np

from .modulation import SUPPORTED_MODULATIONS, bits_per_symbol, map_bits
from .iqio import write_iq_npz


@dataclass(frozen=True)
class SyntheticConfig:
    sample_rate_hz: float = 4_000_000.0
    samples_per_symbol: int = 32
    symbol_count: int = 4_096
    source_count: int = 2
    snr_db: float = 15.0
    seed: int = 7
    interference_band: int = 1
    interference_to_signal_db: float = -15.0
    include_interference: bool = True

    @property
    def symbol_rate_hz(self) -> float:
        return self.sample_rate_hz / self.samples_per_symbol

    def __post_init__(self) -> None:
        if self.sample_rate_hz <= 0 or self.samples_per_symbol < 4:
            raise ValueError("sample rate must be positive and samples_per_symbol at least 4")
        if self.symbol_count < 128:
            raise ValueError("symbol_count must be at least 128")
        if not 1 <= self.source_count <= 5:
            raise ValueError("source_count must be between 1 and 5")
        if self.interference_band not in (0, 1, 2):
            raise ValueError("interference_band must be 0, 1, or 2")


def _carrier_candidates(sample_rate_hz: float) -> np.ndarray:
    """Five separated carriers spanning low, middle, and high IQ bands."""
    anchors = np.asarray([-1.50, -0.75, 0.0, 0.75, 1.50]) * 1_000_000.0
    if np.max(np.abs(anchors)) >= sample_rate_hz * 0.45:
        anchors = np.linspace(-0.40 * sample_rate_hz, 0.40 * sample_rate_hz, 5)
    return anchors.astype(np.float64)


def _band_limited_noise(
    rng: np.random.Generator,
    sample_count: int,
    sample_rate_hz: float,
    center_hz: float,
    bandwidth_hz: float,
) -> np.ndarray:
    noise = rng.standard_normal(sample_count) + 1j * rng.standard_normal(sample_count)
    frequencies = np.fft.fftfreq(sample_count, d=1.0 / sample_rate_hz)
    mask = np.abs(frequencies - center_hz) <= bandwidth_hz / 2.0
    filtered = np.fft.ifft(np.fft.fft(noise) * mask)
    power = float(np.mean(np.abs(filtered) ** 2))
    if power <= np.finfo(float).eps:
        return np.zeros(sample_count, dtype=np.complex128)
    return filtered / np.sqrt(power)


def generate_record(
    config: SyntheticConfig,
    modulations: list[str] | None = None,
) -> tuple[np.ndarray, dict[str, object]]:
    """Create a multi-carrier baseband capture and its evaluation-only labels."""
    rng = np.random.default_rng(config.seed)
    if modulations is None:
        selected_modulations = [
            SUPPORTED_MODULATIONS[int(index)]
            for index in rng.integers(0, len(SUPPORTED_MODULATIONS), size=config.source_count)
        ]
    else:
        if len(modulations) != config.source_count:
            raise ValueError("one modulation label is required for each source")
        if any(item not in SUPPORTED_MODULATIONS for item in modulations):
            raise ValueError(f"modulations must be selected from {SUPPORTED_MODULATIONS}")
        selected_modulations = list(modulations)

    carrier_anchors = _carrier_candidates(config.sample_rate_hz)
    chosen_anchors = np.sort(rng.choice(carrier_anchors, size=config.source_count, replace=False))
    symbol_count = config.symbol_count
    samples_per_symbol = config.samples_per_symbol
    sample_count = symbol_count * samples_per_symbol + samples_per_symbol
    sample_index = np.arange(sample_count, dtype=np.float64)
    combined = np.zeros(sample_count, dtype=np.complex128)
    source_truth: list[dict[str, object]] = []
    individual_powers: list[float] = []

    for source_index, (anchor_hz, modulation) in enumerate(zip(chosen_anchors, selected_modulations)):
        width = bits_per_symbol(modulation)
        bits = rng.integers(0, 2, size=symbol_count * width, dtype=np.uint8)
        symbols = map_bits(bits, modulation)
        pulse = np.repeat(symbols, samples_per_symbol)
        timing_offset = int(rng.integers(0, samples_per_symbol))
        phase_rad = float(rng.uniform(-np.pi, np.pi))
        carrier_hz = float(anchor_hz + rng.uniform(-35_000.0, 35_000.0))
        gain = float(rng.uniform(0.75, 1.25))
        source = np.zeros(sample_count, dtype=np.complex128)
        stop = timing_offset + pulse.size
        source[timing_offset:stop] = gain * pulse * np.exp(
            1j * (2.0 * np.pi * carrier_hz * sample_index[timing_offset:stop] / config.sample_rate_hz + phase_rad)
        )
        combined += source
        individual_powers.append(float(np.mean(np.abs(source) ** 2)))
        source_truth.append(
            {
                "carrier_offset_hz": carrier_hz,
                "modulation": modulation,
                "bandwidth_hz": 0.886 * config.symbol_rate_hz,
                "symbol_rate_hz": config.symbol_rate_hz,
                "samples_per_symbol": samples_per_symbol,
                "timing_offset_samples": timing_offset,
                "phase_rad": phase_rad,
                "bits": bits.astype(int).tolist(),
                "source_index": source_index,
            }
        )

    total_signal_power = float(np.mean(np.abs(combined) ** 2))
    if config.include_interference and config.interference_to_signal_db > -100:
        band_sources = {
            0: [i for i, item in enumerate(source_truth) if float(item["carrier_offset_hz"]) < -250_000],
            1: [i for i, item in enumerate(source_truth) if abs(float(item["carrier_offset_hz"])) <= 250_000],
            2: [i for i, item in enumerate(source_truth) if float(item["carrier_offset_hz"]) > 250_000],
        }
        eligible = band_sources[config.interference_band]
        if eligible:
            target = eligible[0]
        else:
            target = int(np.argmin([abs(float(item["carrier_offset_hz"])) for item in source_truth]))
        center = float(source_truth[target]["carrier_offset_hz"])
        jammer = _band_limited_noise(
            rng,
            sample_count,
            config.sample_rate_hz,
            center,
            max(config.symbol_rate_hz * 0.35, config.sample_rate_hz / sample_count * 8),
        )
        jammer_power = individual_powers[target] * 10.0 ** (config.interference_to_signal_db / 10.0)
        combined += jammer * np.sqrt(jammer_power)

    noise_power = total_signal_power / (10.0 ** (config.snr_db / 10.0))
    awgn = np.sqrt(noise_power / 2.0) * (
        rng.standard_normal(sample_count) + 1j * rng.standard_normal(sample_count)
    )
    combined += awgn
    truth: dict[str, object] = {
        "schema_version": 1,
        "sample_rate_hz": config.sample_rate_hz,
        "samples_per_symbol": config.samples_per_symbol,
        "symbol_rate_hz": config.symbol_rate_hz,
        "snr_db": config.snr_db,
        "interference_band": config.interference_band,
        "interference_to_signal_db": config.interference_to_signal_db,
        "source_count": config.source_count,
        "sources": source_truth,
        "seed": config.seed,
        "generator": "rf_receiver.synthetic.generate_record",
    }
    return combined.astype(np.complex64), truth


def save_record(
    path: str | Path,
    config: SyntheticConfig,
    modulations: list[str] | None = None,
    write_csv: bool = False,
) -> dict[str, object]:
    """Generate a labeled NPZ file and optional raw I/Q CSV companion."""
    samples, truth = generate_record(config, modulations)
    write_iq_npz(path, samples, config.sample_rate_hz, truth)
    if write_csv:
        destination = Path(path).with_suffix(".csv")
        with destination.open("w", encoding="utf-8", newline="") as file:
            file.write("i,q\n")
            for sample in samples:
                file.write(f"{sample.real:.9g},{sample.imag:.9g}\n")
    return truth


def truth_from_json(value: str) -> dict[str, object]:
    """Small validation helper for archived calibration records."""
    parsed = json.loads(value)
    if not isinstance(parsed, dict) or "sources" not in parsed:
        raise ValueError("truth JSON must be an object with a sources list")
    return parsed


def config_to_json(config: SyntheticConfig) -> str:
    """Serialize generator settings for a reproducible manifest."""
    return json.dumps(asdict(config), sort_keys=True)
