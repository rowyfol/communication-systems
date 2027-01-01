---
theme: default
layout: cover
title: From Bits to IQ
info: A focused Python source walkthrough of synthetic IQ generation
colorSchema: light
aspectRatio: 16/9
lineNumbers: true
routerMode: hash
transition: slide-left
---

<div class="eyebrow">P006 · PURE PYTHON SOURCE</div>

# From Bits to IQ

## How the project generates repeatable test signals

<div class="cover-meta">A guided walkthrough of <code>synthetic.py</code> with one small piece of <code>modulation.py</code></div>

<!--
Opening: “I chose one manageable part of the Python project: how synthetic test captures are generated. I’ll trace the data from random bits to a noisy complex-IQ file, then show how a test uses the known truth only for scoring.”
-->

---

# A deliberately small scope

<div class="three-cards">
  <div class="card card-blue"><div class="card-kicker">MAIN STORY</div><h3>Generate a capture</h3><p><code>src/rf_receiver/synthetic.py</code></p></div>
  <div class="card card-lilac"><div class="card-kicker">ONE PREREQUISITE</div><h3>Bits → symbols</h3><p><code>map_bits()</code> in <code>modulation.py</code></p></div>
  <div class="card card-gold"><div class="card-kicker">ONE CHECK</div><h3>Test the result</h3><p>One focused test from <code>test_blind_analysis.py</code></p></div>
</div>

<div class="callout"><strong>Not this talk:</strong> a line-by-line explanation of the entire receiver, experiment runner, or other implementations.</div>

<!--
Make the boundary explicit. Knowing the project has other files does not mean you need to teach all of them. This talk is about the generator and how its output can be checked.
-->

---

# The question behind the generator

<div class="question">How can we test a receiver when we need to know what signal it should have found?</div>

- Generate a signal with controlled settings.
- Keep the exact settings and labels as **ground truth** for scoring.
- Give the receiver the IQ samples and required settings—not the answer key.

<div class="small-note">That separation lets the project compare estimates with known simulated truth.</div>

<!--
Explain that test data has two roles: IQ is the receiver input; truth is evaluation metadata. The truth is useful to test and measure the receiver, but would invalidate a blind-receiver test if supplied as a receiver hint.
-->

---

# One capture, built in stages

<img src="./assets/signal-chain.svg" class="signal-figure" alt="Synthetic signal generation stages and separate ground-truth branch" />

<div class="source-ref">Conceptual overview of <code>synthetic.py</code>; the full code follows.</div>

<!--
Walk left-to-right. The random source symbols are repeated to make rectangular pulses, shifted in complex baseband, and summed. Interference and AWGN are added after the clean sources. A separate truth record stores the generated parameters.
-->

---

# Five terms worth knowing

| Term | Meaning here | Default / example |
|---|---|---:|
| **IQ sample** | One complex value: I is real, Q is imaginary | `I + 1j*Q` |
| **Sample rate** `Fs` | IQ values per second | 4,000,000 samples/s |
| **Samples/symbol** `sps` | Repeated samples representing one symbol | 32 |
| **Symbol rate** `Rs` | `Fs / sps` | 125,000 symbols/s |
| **SNR** | Signal power compared with noise power, in dB | 15 dB |

<div class="callout">With `Fs = 4 MHz` and `sps = 32`, the configured symbol rate is `125 ksymbols/s`.</div>

<!--
Use “symbol” rather than “bit”: a symbol is one point in a constellation and can represent one or more bits. The project assumes samples-per-symbol is supplied; the generator is not estimating a clock.
-->

---

# A symbol is a point in the complex plane

<div class="visual-two">
  <div>
    <p>The generator calls <code>map_bits(bits, modulation)</code>.</p>
    <ul>
      <li>Group bits by the modulation's width.</li>
      <li>Use each group as a constellation-point index.</li>
      <li>More constellation points carry more bits per symbol.</li>
    </ul>
    <div class="small-note">I = horizontal axis · Q = vertical axis</div>
  </div>
  <img src="./assets/constellation-grid.svg" alt="BPSK, QPSK, 8-PSK, and 16-QAM constellation diagrams" />
</div>

<!--
Explain one point only, for example QPSK 00 at the upper-right in this project's mapping. More points let each symbol encode more bits, but the receiver has to distinguish more possible locations.
-->

---

# The bit-to-symbol mapping code

```python
# src/rf_receiver/modulation.py · lines 74–86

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
```

**Read it in three moves:** validate bits → reshape into fixed-width groups → use each group to select a complex constellation point.

<!--
The complete map_bits function is shown because it is the key dependency from modulation.py. For QPSK, width is 2: groups such as 00, 01, 11, 10 select one of four points. The point is represented as a complex number. The preceding diagram labels QPSK according to the actual mapping in this repository.
-->

---

# Configure a reproducible capture

```python
# src/rf_receiver/synthetic.py · lines 20–34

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
```

<div class="callout"><code>frozen=True</code> makes the settings object immutable after creation; <code>symbol_rate_hz</code> is derived from the two clock settings.</div>

<!--
A dataclass keeps a capture's settings together. Frozen means fields cannot be reassigned after construction. Defaults are examples, not values that every run must use.
-->

---

# Validate settings before generating samples

```python
# src/rf_receiver/synthetic.py · lines 36–45

def __post_init__(self) -> None:
    if self.sample_rate_hz <= 0 or self.samples_per_symbol < 4:
        raise ValueError("sample rate must be positive and samples_per_symbol at least 4")
    if self.symbol_count < 128:
        raise ValueError("symbol_count must be at least 128")
    if not 1 <= self.source_count <= 5:
        raise ValueError("source_count must be between 1 and 5")
    if self.interference_band not in (0, 1, 2):
        raise ValueError("interference_band must be 0, 1, or 2")
```

- Fail early for values the generator does not support.
- The five-source maximum is a project limit, not a universal RF limit.
- Interference bands are indexed `0`, `1`, and `2`.

<!--
This method runs after the dataclass fields are initialized. The validation prevents invalid settings from causing confusing downstream array or signal-generation errors.
-->

---

# Random, but repeatable

```python
# src/rf_receiver/synthetic.py · lines 72–91

def generate_record(config, modulations=None):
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
```

<div class="callout"><strong>Seed:</strong> the same configuration and seed let an experiment regenerate the same intended random scenario.</div>

<div class="source-ref">Excerpt omits the type annotations/docstring for readability; behavior is from <code>generate_record()</code>.</div>

<!--
The seed initializes NumPy's random-number generator. A user can either let the generator pick modulation types or explicitly provide one modulation per source. Carrier anchors are chosen without replacement, so two sources do not start at the same anchor.
-->

---

# Place sources across the IQ band

```python
# src/rf_receiver/synthetic.py · lines 47–52

def _carrier_candidates(sample_rate_hz: float) -> np.ndarray:
    """Five separated carriers spanning low, middle, and high IQ bands."""
    anchors = np.asarray([-1.50, -0.75, 0.0, 0.75, 1.50]) * 1_000_000.0
    if np.max(np.abs(anchors)) >= sample_rate_hz * 0.45:
        anchors = np.linspace(-0.40 * sample_rate_hz, 0.40 * sample_rate_hz, 5)
    return anchors.astype(np.float64)
```

At the default 4 MHz sample rate, the candidate anchors are **−1.5, −0.75, 0, +0.75, +1.5 MHz**. The final carrier for each source is jittered slightly around its chosen anchor.

<!--
The anchors are designed to spread sources apart for this receiver's peak-detection assumptions. For smaller sample rates, the function moves the anchors inward. These are baseband offsets, not absolute RF carrier frequencies.
-->

---

# Size the capture frame

```python
# src/rf_receiver/synthetic.py · lines 92–99

symbol_count = config.symbol_count
samples_per_symbol = config.samples_per_symbol
sample_count = symbol_count * samples_per_symbol + samples_per_symbol
sample_index = np.arange(sample_count, dtype=np.float64)
combined = np.zeros(sample_count, dtype=np.complex128)
source_truth: list[dict[str, object]] = []
individual_powers: list[float] = []
```

<div class="big-equation">4,096 symbols × 32 samples/symbol + 32 = <strong>131,104 IQ samples</strong></div>

<div class="small-note">The extra `samples_per_symbol` provides room for a random starting timing offset.</div>

<!--
The capture is a one-dimensional array of complex samples. The extra samples let the pulse be shifted by any integer offset from zero through sps minus one without running beyond the allocated array.
-->

---

# Build one source: bits → symbols → pulse

```python
# src/rf_receiver/synthetic.py · lines 100–105

for source_index, (anchor_hz, modulation) in enumerate(zip(chosen_anchors, selected_modulations)):
    width = bits_per_symbol(modulation)
    bits = rng.integers(0, 2, size=symbol_count * width, dtype=np.uint8)
    symbols = map_bits(bits, modulation)
    pulse = np.repeat(symbols, samples_per_symbol)
    timing_offset = int(rng.integers(0, samples_per_symbol))
```

- `width` is bits per symbol: 1, 2, 3, or 4.
- `np.repeat` makes a rectangular pulse: each symbol is held for `sps` samples.
- `timing_offset` chooses an integer sample shift within one symbol period.

<!--
This is the core bridge between modulation.py and synthetic.py: random bits are grouped into symbols, then each complex symbol is repeated to form a simple rectangular waveform.
-->

---

# Shift and scale the source in complex baseband

```python
# src/rf_receiver/synthetic.py · lines 106–115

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
```

<div class="callout">`exp(1j·θ) = cos(θ) + j sin(θ)`: the rotation changes the I/Q phase as time advances.</div>

<!--
Point out the three randomized channel-like effects: timing offset, phase, and gain. The complex exponential shifts the signal in frequency. Each source is added to the same combined capture array.
-->

---

# Keep the answer key for scoring

```python
# src/rf_receiver/synthetic.py · lines 116–128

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
```

Truth records what was generated: carrier offset, modulation, approximate bandwidth, timing, phase, and original bits.

<div class="callout"><strong>Boundary:</strong> this metadata is for evaluation. It is not an argument to <code>analyze_iq()</code>.</div>

<!--
The bandwidth expression 0.886 times symbol rate is the rectangular pulse's approximate full 3 dB bandwidth. The list of original bits makes scoring possible. Keep stressing that truth is separate from receiver input.
-->

---

# Optional interference: shape noise in frequency

```python
# src/rf_receiver/synthetic.py · lines 55–69

def _band_limited_noise(rng, sample_count, sample_rate_hz, center_hz, bandwidth_hz):
    noise = rng.standard_normal(sample_count) + 1j * rng.standard_normal(sample_count)
    frequencies = np.fft.fftfreq(sample_count, d=1.0 / sample_rate_hz)
    mask = np.abs(frequencies - center_hz) <= bandwidth_hz / 2.0
    filtered = np.fft.ifft(np.fft.fft(noise) * mask)
    power = float(np.mean(np.abs(filtered) ** 2))
    if power <= np.finfo(float).eps:
        return np.zeros(sample_count, dtype=np.complex128)
    return filtered / np.sqrt(power)
```

<div class="source-ref">The slide shortens this helper's type-annotated signature; the body follows <code>synthetic.py</code>.</div>

1. Make complex white noise.
2. FFT it and keep bins in a band around `center_hz`.
3. IFFT back to time samples and normalize its average power.

<!--
This helper produces a controlled band-limited noise-like interferer. The FFT mask is an ideal rectangular frequency mask in this simplified synthetic model.
-->

---

# Choose where the interferer lands

```python
# src/rf_receiver/synthetic.py · lines 130–142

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
```

The setting picks low, middle, or high baseband band. If that band has no source, the generator uses the source nearest zero offset.

<!--
This is a synthetic interference placement rule, not a physical jammer-tracking algorithm. The target's carrier center is used as the center frequency for the noise helper.
-->

---

# Set interference power and add AWGN

```python
# src/rf_receiver/synthetic.py · lines 143–157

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
```

<div class="callout">For complex AWGN, power is split evenly between the independent I and Q noise components.</div>

<!--
The dB-to-linear conversion is 10^(dB/10) for power. The AWGN target uses total clean signal power, measured before interference is added. That detail is useful if someone asks exactly how this code defines SNR.
-->

---

# Return both the capture and its truth

```python
# src/rf_receiver/synthetic.py · lines 158–171

truth = {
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
```

The signal becomes `complex64` for the returned capture; truth stays a regular Python dictionary.

<!--
The result is a pair. This interface makes it possible for tests and experiments to pass only samples to the receiver while retaining truth for later evaluation.
-->

---

# Write the generated data to disk

```python
# src/rf_receiver/synthetic.py · lines 174–189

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
```

- `.npz` is the compact default: complex IQ plus sample-rate metadata and optional truth JSON.
- `--csv` adds readable `i,q` columns, but is much larger.

<div class="source-ref">The `.npz` writer is <code>write_iq_npz()</code> in <code>src/rf_receiver/iqio.py</code>.</div>

<!--
This is the file-writing wrapper. The generator itself can return arrays directly; save_record is for creating repeatable input files. The optional CSV has one row per complex sample split into real and imaginary values.
-->

---

# Run the generator from the project root

```bash
python -m rf_receiver.experiment generate \
  --output results/synthetic/demo_capture.npz \
  --sources 3 --snr-db 15 --seed 42 \
  --modulations BPSK QPSK 16QAM --csv
```

<div class="three-cards compact-cards">
  <div class="card"><strong>3</strong><br>sources</div>
  <div class="card"><strong>15 dB</strong><br>requested SNR</div>
  <div class="card"><strong>42</strong><br>repeatable seed</div>
</div>

This uses the default `Fs = 4 MHz`, `sps = 32`, and `4,096` symbols/source. The default interference setting is also enabled.

<!--
The command comes from the root README and matches the CLI parser. From a clean checkout, install the Python package as described in the root README before running it. Do not run this command from the presentation directory unless the Python package is installed or on PYTHONPATH.
-->

---

# What goes to the receiver—and what does not

<div class="truth-columns">
  <div class="card card-blue"><div class="card-kicker">RECEIVER INPUT</div><h3>IQ samples</h3><p>Known sample rate</p><p>Declared samples/symbol</p><p>No source labels or original bits</p></div>
  <div class="card card-lilac"><div class="card-kicker">EVALUATOR ONLY</div><h3>Ground truth</h3><p>True source count</p><p>True modulation / carrier / timing</p><p>Original generated bits</p></div>
</div>

<div class="source-ref"><code>load_iq()</code> returns <code>IQRecord(samples, sample_rate_hz, source_path)</code>; truth is read separately for scoring. See <code>src/rf_receiver/iqio.py</code>.</div>

<!--
This is a project integrity point: a test may keep truth next to the generated capture, but load_iq intentionally does not put it into the receiver record. The receiver's analyze_iq API accepts samples and known settings, not the truth dictionary.
-->

---

# One test checks the complete path

```python
# tests/test_blind_analysis.py · lines 11–28

def test_blind_multisource_receiver_uses_iq_not_transmitter_frame():
    config = SyntheticConfig(
        source_count=3, snr_db=20.0, seed=42,
        symbol_count=4_096, include_interference=False,
    )
    samples, truth = generate_record(config, ["BPSK", "QPSK", "16QAM"])
    result = analyze_iq(samples, config.sample_rate_hz, config.samples_per_symbol, "constellation")
    metrics = evaluate_blind_trial(result, truth, processing_time_s=0.01)

    assert result.source_count == 3
    assert metrics["source_count_exact"] == 1.0
    assert metrics["modulation_accuracy"] == 1.0
    assert metrics["carrier_rmse_hz"] < 20.0
    assert metrics["nmse"] < 0.02
```

The test scores against `truth` **after** `analyze_iq()` runs. Here, `processing_time_s=0.01` is a fixed test argument, not a measured runtime.

<!--
This is the one receiver touchpoint you need to explain. The generator produces samples and truth; analyze_iq receives samples and settings; the evaluator then compares the result to truth. The assertions specify expected success for this high-SNR deterministic case. Do not generalize this one test to all SNRs or all real captures.
-->

---

# What this generator assumes

- It is **offline synthetic IQ**, not an SDR capture or live receiver.
- Pulse shaping is rectangular; `samples_per_symbol` is known and configured.
- Source carriers are selected to be separated; overlapping signals are not the focus.
- Interference is a controlled band-limited noise approximation, plus AWGN.
- Carrier values are baseband offsets relative to IQ center—not absolute RF tuning frequencies.
- One high-SNR passing test does not prove every condition works; broader sweeps test harder cases.

<!--
These caveats keep the claims accurate. A good project presentation includes where the simulation model stops being representative of real-world radio conditions.
-->

---

# The short version

<div class="takeaway">Seeded bits → constellation points → rectangular pulses → frequency-shifted sources → IQ mixture + noise</div>

The generator keeps a separate truth record so experiments can measure receiver estimates without giving the answer to the receiver.

<div class="question small-question">Questions?</div>

<!--
Closing line: “The part I focused on is the controlled input to the receiver. I can explain each generation step and how the test uses its truth record after analysis.” Avoid claiming authorship you do not have; describe accurately what you studied, changed, ran, or integrated.
-->

---

# Appendix · reproducibility metadata helpers

These helpers support saving settings and reading archived truth. They are useful to recognize, but they do not need a deep explanation in the main talk.

```python
# src/rf_receiver/synthetic.py · lines 192–202

def truth_from_json(value: str) -> dict[str, object]:
    """Small validation helper for archived calibration records."""
    parsed = json.loads(value)
    if not isinstance(parsed, dict) or "sources" not in parsed:
        raise ValueError("truth JSON must be an object with a sources list")
    return parsed


def config_to_json(config: SyntheticConfig) -> str:
    """Serialize generator settings for a reproducible manifest."""
    return json.dumps(asdict(config), sort_keys=True)
```

<!--
truth_from_json validates the minimum expected shape. config_to_json serializes the dataclass fields in stable key order for experiment manifests.
-->

---

# Appendix · imports show the module boundary

```python
# src/rf_receiver/synthetic.py · lines 8–17

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path

import numpy as np

from .modulation import SUPPORTED_MODULATIONS, bits_per_symbol, map_bits
from .iqio import write_iq_npz
```

`synthetic.py` reuses symbol mapping and IQ writing rather than implementing those utilities a second time.

<!--
This closes the source-level story: synthetic depends on modulation for symbols and iqio for file writing. The displayed excerpt leaves out blank lines only.
-->

---

# Sources & further reading

- Main generator in this repository: `src/rf_receiver/synthetic.py`
- Symbol mapping: `src/rf_receiver/modulation.py`
- File input/output: `src/rf_receiver/iqio.py`
- Test shown here: `tests/test_blind_analysis.py`
- Project setup and scope: root `README.md`
- Slidev hosting guide: [sli.dev/guide/hosting](https://sli.dev/guide/hosting.html)
- Visual-structure inspiration: [PyCon APAC 2023 Slidev talk](https://github.com/peacock0803sz/slides/blob/7d41aa5e89ad8627cb68ae2cdbfe1681017b0408/talks/pyconapac2023/pyconapac2023.md)

<div class="small-note">The reference informs the talk structure; code excerpts, explanations, and diagrams here are specific to this project.</div>

<!--
End. The appendix and source list can be skipped if time is short; keep the main story on generator inputs, per-source construction, noise, file output, and one test.
-->

<style>
:root {
  --slidev-theme-primary: #167c86;
  --slidev-theme-secondary: #b47859;
}

.slidev-layout {
  color: #20343d;
  background:
    radial-gradient(ellipse at 8% 5%, rgba(201, 230, 232, 0.44), transparent 32%),
    radial-gradient(ellipse at 96% 92%, rgba(238, 218, 203, 0.40), transparent 34%),
    #fbfcfc;
}

.slidev-layout h1,
.slidev-layout h2,
.slidev-layout h3 {
  color: #173b48;
  letter-spacing: -0.025em;
}

.slidev-layout h1 { font-weight: 760; }
.slidev-layout h2 { font-weight: 700; }
.slidev-layout p,
.slidev-layout li,
.slidev-layout td { color: #314c56; }

.slidev-layout pre {
  border: 1px solid #d8e3e6;
  border-radius: 12px;
  box-shadow: 0 8px 26px rgba(25, 57, 66, 0.08);
  font-size: 0.70em;
  line-height: 1.28;
}

.eyebrow,
.card-kicker {
  color: #167c86;
  font-size: 0.76rem;
  font-weight: 800;
  letter-spacing: 0.13em;
  text-transform: uppercase;
}

.cover-meta,
.source-ref,
.small-note {
  color: #637982;
  font-size: 0.78rem;
}

.cover-meta { margin-top: 1.6rem; }
.source-ref { margin-top: 0.7rem; }

.three-cards,
.truth-columns {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 1rem;
  margin: 1.5rem 0;
}

.truth-columns { grid-template-columns: repeat(2, minmax(0, 1fr)); }

.card {
  border: 1px solid #d8e4e7;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.83);
  padding: 1rem 1.15rem;
  box-shadow: 0 8px 24px rgba(30, 66, 76, 0.06);
}

.card h3 { margin: 0.45rem 0; }
.card p { margin: 0.3rem 0; }
.card-blue { background: #eef7fb; }
.card-lilac { background: #f5f1fb; }
.card-gold { background: #fff7e9; }

.compact-cards { grid-template-columns: repeat(3, 1fr); max-width: 680px; }
.compact-cards .card { text-align: center; font-size: 0.86rem; }
.compact-cards strong { color: #167c86; font-size: 1.3rem; }

.callout {
  border-left: 4px solid #d19a65;
  border-radius: 0 12px 12px 0;
  background: rgba(255, 247, 233, 0.82);
  margin: 1rem 0;
  padding: 0.7rem 1rem;
}

.question {
  border: 1px solid #cfe1e4;
  border-radius: 22px;
  background: rgba(239, 248, 249, 0.88);
  color: #164b59;
  font-size: 1.55rem;
  font-weight: 700;
  line-height: 1.3;
  margin: 2rem auto;
  max-width: 850px;
  padding: 1.5rem 2rem;
  text-align: center;
}

.small-question { max-width: 430px; padding: 0.7rem 1rem; }

.signal-figure { display: block; margin: 0.4rem auto 0; max-height: 430px; width: 100%; }

.visual-two {
  align-items: center;
  display: grid;
  gap: 1.2rem;
  grid-template-columns: 0.72fr 1.28fr;
  margin-bottom: 0.3rem;
}

.visual-two img { width: 100%; }
.visual-two ul { padding-left: 1.2rem; }
.visual-two li { margin: 0.4rem 0; }

.big-equation {
  background: #eef7f7;
  border-radius: 15px;
  color: #1a5863;
  font-size: 1.35rem;
  margin: 1rem auto;
  padding: 0.85rem 1.2rem;
  text-align: center;
}

.takeaway {
  background: linear-gradient(100deg, #eaf5f5, #f6f0fa 55%, #fff5e8);
  border: 1px solid #d8e2e6;
  border-radius: 22px;
  color: #164450;
  font-size: 1.55rem;
  font-weight: 750;
  line-height: 1.45;
  margin: 2rem 0 1.2rem;
  padding: 1.4rem;
  text-align: center;
}

.slidev-layout table { font-size: 0.86em; }
.slidev-layout th { color: #164b59; }
</style>
