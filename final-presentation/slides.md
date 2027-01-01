---
title: P006 — Final Presentation
titleTemplate: '[Communication Systems] %s'
lineNumbers: true
theme: '@peacock0803sz/theme-watercolors'
presenter: dev
aspectRatio: 16/9
layout: cover
---

# Blind Analysis <br> of IQ Signals

## P006 — Ashkan Namjoo, <br> Communication Systems 1

<!--
Hello. This is my final presentation for project P006. I will explain the whole project: how I generate test IQ files, how the receiver estimates the signals inside a file, how I compare three modulation classifiers, and what the measured results are.
-->

---
layout: toc
---

# Table of Contents

<ol>
  <li>The problem
    <ol><li class="gray">Known and unknown, signal model</li></ol>
  </li>
  <li>Generating test signals
    <ol><li class="gray">synthetic.py step by step</li></ol>
  </li>
  <li>The receiver
    <ol><li class="gray">Counting, isolating, carrier and timing fit</li></ol>
  </li>
  <li>Three classifiers and experiments
    <ol><li class="gray">Comparison, protocol, results, limits</li></ol>
  </li>
</ol>

<!--
Four parts. First the problem, then the generator, then the receiver, and at the end the classifiers, the experiments and the results.
-->

---

# What is this project?

- One IQ file in; 1 to 5 signals mixed inside it
- Each has its own carrier and modulation — not given
- The program must estimate them from the samples only

| Known | Not known |
|---|---|
| IQ samples, sample rate 4 MHz | number of signals (1–5) |
| samples per symbol: 32 | carrier, modulation, phase, timing, bits |

Output per signal: carrier offset, bandwidth, modulation, bits.

<!--
The idea is simple. A file contains complex samples, and more than one transmitter can be inside it. Only the samples, the sample rate and the samples per symbol are given. Everything else must be estimated. That is why it is called blind analysis.
-->

---

# The signal model

$$ r[n] = \sum_{k=1}^{K} a_k\, x_k[n-d_k]\, e^{j(2\pi f_k n/F_s + \varphi_k)} + v[n] + w[n] $$

- $x_k$ = symbols of signal $k$, $f_k$ = its carrier offset
- $a_k, d_k, \varphi_k$ = gain, timing delay, phase — all unknown
- $v[n]$ = narrowband interference, $w[n]$ = AWGN noise
- The exponential parks each signal at its own place in frequency
- Symbol rate: $R_s = F_s/32 = 125$ ksym/s

<!--
This equation is the whole project in one line. Each signal is shifted to its carrier frequency by the exponential, then all signals are added, plus interference and noise. The generator builds this equation. The receiver must undo it.
-->

---

# What was done

- `synthetic.py` — generates test IQ files with known answers
- `blind_receiver.py` — counts, isolates and demodulates signals
- `classifiers.py` — three modulation classifiers, compared fairly
- `experiment.py` — generate / analyze / sweep / sensitivity commands
- Unit tests, measured results over 450 captures, this presentation

Modulations: BPSK, QPSK, 8-PSK, 16-QAM. Python + NumPy only.

<!--
These are the main files. The generator makes test files, the receiver analyzes them, and the experiment runner measures the errors. Everything is Python with NumPy, no special DSP library.
-->

---
layout: section
---

# Generating test signals

## No real recording with known answers — so I make my own test files

<!--
First part: the generator. I need files where I know the correct answer, so I can measure the receiver error. Same seed gives the same file, so results can be repeated.
-->

---

# Settings: `SyntheticConfig`

```python
@dataclass(frozen=True)
class SyntheticConfig:
    sample_rate_hz: float = 4_000_000.0
    samples_per_symbol: int = 32
    symbol_count: int = 4_096
    source_count: int = 2
    snr_db: float = 15.0
    seed: int = 7
    interference_band: int = 1
```

<div style="font-size:0.5em;line-height:1.35;opacity:0.92">Line by line: 4 million samples per second · 32 samples make one symbol · 4096 symbols per signal · 2 signals · signal 15 dB stronger than noise · `seed` = starting number for randomness (same seed → same file) · interference in the middle band. `frozen=True` = settings cannot change during a run.</div>

<!--
All settings are in one place. In experiments I change source count, SNR and seed many times, so they must be easy to change. The code also checks the values, for example source count must be between 1 and 5.
-->

---

# Step 1 — Bits become symbols

```python
width = bits_per_symbol(modulation)          # QPSK -> 2
bits = rng.integers(0, 2, size=symbol_count * width)
symbols = map_bits(bits, modulation)

groups = bit_array.reshape(-1, width)        # group the bits
labels = groups @ (1 << np.arange(width - 1, -1, -1))
return points[labels]                        # pick the points
```

<div style="font-size:0.5em;line-height:1.35;opacity:0.92">Line by line: `width` = bits in one symbol · `rng.integers(0,2,...)` = random 0s and 1s · `reshape` cuts bits into small groups · `@` multiplies by powers of two, bits become a number · `points[labels]` takes the constellation point with that number. Example: QPSK bits 1,0 → label 2 → third point.</div>

<!--
We do not send bits one by one. We group them and send one symbol. QPSK groups 2 bits, so it has 4 points. 16-QAM groups 4 bits and has 16 points, but the points are closer, so noise hurts more.
-->

---

# The four constellations

<img src="/constellations.svg" class="h-76 mx-auto" />

Top: clean symbols. Bottom: same symbols with noise. Red: ideal points.

<!--
BPSK has 2 points, QPSK 4, 8-PSK 8 points on a circle, 16-QAM 16 points in a grid. With noise, 16-QAM suffers most because its points are close. The classifier later must decide which of these clouds it is looking at.
-->

---

# Step 2 — Repeat, then shift to carrier

```python
pulse = np.repeat(symbols, samples_per_symbol)
timing_offset = int(rng.integers(0, samples_per_symbol))
phase_rad = float(rng.uniform(-np.pi, np.pi))
carrier_hz = float(anchor_hz + rng.uniform(-35_000.0, 35_000.0))
gain = float(rng.uniform(0.75, 1.25))
source[timing_offset:stop] = gain * pulse * np.exp(
    1j * (2.0*np.pi*carrier_hz*sample_index[...]/Fs + phase_rad))
```

Why shift? Without it all signals sit at 0 Hz, on top of each other. Shifting gives each its own place, like radio stations.

<div style="font-size:0.5em;line-height:1.35;opacity:0.92">Line by line: `np.repeat` holds each symbol for 32 samples · `timing_offset` = starts a few samples late · `phase_rad` = starting angle · `carrier_hz` = anchor + random shift · `gain` = volume · the rotating exponential moves the signal to the carrier. `1j` is Python's imaginary unit.</div>

<!--
Each symbol fills 32 sample positions, a rectangular pulse. Then I choose random timing, phase, exact carrier near an anchor, and gain. Multiplying by the exponential moves the signal to its carrier frequency. Anchors are minus 1.5 to plus 1.5 megahertz, so signals stay separated.
-->

---

# Step 3 — Interference and noise

```python
jammer = _band_limited_noise(rng, sample_count, Fs, center,
                             bandwidth_hz=symbol_rate_hz * 0.35)
combined += jammer * np.sqrt(jammer_power)   # -15 dB vs target

noise_power = total_signal_power / 10**(config.snr_db/10)
awgn = np.sqrt(noise_power / 2.0) * (rng.standard_normal(N)
    + 1j * rng.standard_normal(N))
combined += awgn
```

- Interference: one narrow band (~44 kHz) on one signal, like a leaking station
- AWGN: noise everywhere. 15 dB → signal ≈32× stronger

<div style="font-size:0.5em;line-height:1.35;opacity:0.92">Line by line: keep only a narrow band (FFT, delete outside, inverse FFT) · `10**(dB/10)` = decibels back to a ratio · `sqrt`: power = amplitude squared · `standard_normal` = bell-curve numbers · real = I, imaginary = Q.</div>

<!--
Two different problems. Interference is concentrated in one small band on top of one signal. AWGN is everywhere. SNR sets the noise power: at 15 dB the signal is about 32 times stronger than the noise, at minus 15 dB the noise wins and the signals drown.
-->

---

# Saving the file, and the truth

```python
samples, truth = generate_record(config, modulations)
write_iq_npz(path, samples, config.sample_rate_hz, truth)
```

- File = IQ samples + sample rate
- `truth` = real answers (carriers, modulations, bits), saved only for scoring
- The receiver loader does not pass the truth to the receiver

```bash
python -m rf_receiver.experiment generate \
  --output results/synthetic/demo.npz \
  --sources 3 --snr-db 15 --seed 42 \
  --modulations BPSK QPSK 16QAM --csv
```

<div style="font-size:0.5em;line-height:1.35;opacity:0.92">Flags: `--sources` how many signals · `--snr-db` noise level · `--seed` which random file · `--csv` also save i,q as text. `.npz` = NumPy file with arrays inside.</div>

<!--
This separation is important for honest results. The truth is saved for scoring the experiments, but when the receiver loads the file it gets only samples and sample rate. It never sees the answers.
-->

---
layout: section
---

# The receiver

## Count in frequency, isolate one signal, fix carrier and timing

<!--
Second part: the receiver. It undoes the generator equation step by step.
-->

---

# Receiver pipeline

```mermaid
flowchart LR
    A[IQ file] --> B[Welch PSD]
    B --> C[Count peaks]
    C --> D[Mix to baseband<br/>+ filter]
    D --> E[Carrier + timing fit]
    E --> F[Average per symbol]
    F --> G[Classify]
    G --> H[Bits]
```

All in `blind_receiver.py`, entry point `analyze_iq()`. It receives only samples, sample rate and samples per symbol.

<!--
Counting is a frequency question, so spectrum first. Then for each signal: shift to zero, filter out the neighbours, fix the remaining carrier error and timing, average each symbol, classify the cloud, and demap to bits.
-->

---

# Counting: Welch PSD

One FFT of a noisy capture jumps randomly; real peaks drown in fake ones. Welch: chop into overlapping segments, FFT each, average the power. Noise fluctuations average down, real signals survive.

<img src="/psd.svg" class="h-48 mx-auto" />

Three sources, three bumps. At −9 dB they sink into the floor.

<!--
Averaging does not remove noise power, it removes the randomness of the estimate. The floor becomes smooth and the bumps become visible. At low SNR the bumps are under the floor, and counting fails there first. Remember this for the results.
-->

---

# From bumps to a count — `scan_sources()`

```python
smooth = np.convolve(psd, np.ones(smoothing_bins)
                     / smoothing_bins, "same")
integrated = np.convolve(smooth, np.ones(integration_bins), "same")
log_integrated = 10.0 * np.log10(np.maximum(integrated, tiny))
baseline_db = float(np.percentile(log_integrated, 35.0))
peak_indices = _local_maxima(log_integrated)
peak_indices = peak_indices[log_integrated[peak_indices]
                            >= baseline_db + peak_excess_db]
minimum_separation_hz = max(3.0 * symbol_rate_hz, 0.012 * Fs)
```

<div style="font-size:0.5em;line-height:1.35;opacity:0.92">Line by line: smooth the spectrum · add up power over about two symbol-rates of bandwidth, because a signal spreads its power · floor from the 35th percentile, so signals do not raise their own floor · keep peaks above floor + threshold · minimum separation so sidelobes are not counted as signals · strongest first, at most 5. Center = power-weighted centroid, width = walk to half power (3 dB bandwidth).</div>

<!--
The threshold was tuned on separate calibration data: 6 dB above the floor gave the smallest counting error. The centroid gives a finer carrier estimate than the peak bin alone, and the half-power walk is the 3 dB bandwidth definition applied directly.
-->

---

# Isolate one signal: mix and filter

```python
downconverted = values * np.exp(-2j * np.pi * center_hz
                                * sample_index / Fs)
cutoff = min(2.60 * symbol_rate_hz, 0.45 * Fs)
mask[distance >= cutoff + transition] = 0.0
mask[taper] = 0.5 * (1.0 + np.cos(
    np.pi * (distance[taper] - cutoff) / transition))
return np.fft.ifft(np.fft.fft(downconverted) * mask)
```

- Inverse exponential: signal → 0 Hz, neighbours move far away
- Tapered mask keeps ±2.6 symbol-rates, deletes the rest

<div style="font-size:0.5em;line-height:1.35;opacity:0.92">Line by line: `-2j` is the generator's shift with the opposite sign, using our estimated carrier · `mask` is 1 near zero frequency, 0 far away, smooth in between · multiply in frequency, inverse FFT back to time. A hard cut would ring in time, so the edge is tapered.</div>

<!--
This is the model equation run backwards. The generator multiplied by e to the plus j, we multiply by e to the minus j. Our signal lands at zero, the neighbours land far away, and the low-pass mask deletes them.
-->

---

# The constellation still spins: carrier fit

Carrier estimate is close, not exact: leftover error keeps rotating the symbols. Inside one symbol data does not change, so compare samples a short lag apart — only the spin differs.

```python
lag = max(1, samples_per_symbol // 4)
valid = (phase_in_symbol >= guard) & \
        (phase_in_symbol + lag <= samples_per_symbol - guard)
correlation = np.sum(values[indices[valid]]
                     * np.conjugate(values[indices[valid] - lag]))
return float(np.angle(correlation) * Fs / (2.0 * np.pi * lag))
```

<div style="font-size:0.5em;line-height:1.35;opacity:0.92">Line by line: lag = 8 samples, quarter of a symbol · `valid` keeps pairs safely inside one symbol, boundary pairs carry a data jump and are excluded · correlation angle = phase change over the lag · last line converts angle to hertz. A second stage raises symbols to a power that erases the data and finds the leftover tone.</div>

<!--
Phase grows linearly with time when the carrier is off. Averaging the correlation over the whole capture cancels the noise. After correction, the constellation stops spinning and stands still.
-->

---

# Timing, then one number per symbol

```python
differences = np.abs(values[1:] - values[:-1]) ** 2
phases = np.arange(1, values.size) % samples_per_symbol
energy_by_phase = np.bincount(phases, weights=differences, ...)
timing_offset = int(np.argmax(energy_by_phase))

blocks = values[start : start + usable * L].reshape(-1, L)
symbols = np.mean(blocks, axis=1)
```

- Inside a symbol samples are almost equal; at a boundary the value jumps
- Averaging 32 samples = matched filter for the rectangular pulse, noise power drops ~32×

<div style="font-size:0.5em;line-height:1.35;opacity:0.92">Line by line: squared difference between neighbour samples · group by position inside the symbol period (`%` = remainder) · the position with most jump energy is the boundary · `reshape(-1, L)` cuts the stream into symbol blocks · `mean` averages each block into one symbol.</div>

<!--
Now we have clean symbols for one signal. The same steps repeat for every counted signal. Next question: which modulation is this cloud?
-->

---
layout: section
---

# Three classifiers

## Same symbols in, three different judges

<!--
Third part: classification. All three methods receive identical symbols, so the comparison is fair. Only the judge changes.
-->

---

# Method 1 and the six features

Fit: closest ideal constellation wins: $J_m = \frac{1}{N}\sum_i \min_c |z_i-c|^2 + 0.01\log_2|\mathcal{C}_m|$

```python
normalized = values / np.sqrt(np.mean(np.abs(values) ** 2))
magnitude = np.abs(normalized)
phase_only = normalized / np.maximum(magnitude, 1e-8)
radial = [np.mean(magnitude**4), np.mean(magnitude**6)]
phase_moments = [abs(np.mean(phase_only**m))
                 for m in (2, 4, 8, 16)]
```

<div style="font-size:0.5em;line-height:1.35;opacity:0.92">Penalty charges dense constellations (16-QAM would fake-fit anything). Radial: PSK one ring, 16-QAM three radii. Phase moments light up at M=2,4,8. Normalization hides gain and rotation.</div>

<!--
Method 1 is the most direct. Methods 2 and 3 use six numbers that summarize the cloud shape. BPSK lights up the second phase moment, QPSK the fourth, 8-PSK the eighth.
-->

---

# GLRT vs. SVM, and the comparison

```python
if method == "glrt":
    likelihood = np.sum((features - means)**2 / variances
                        + np.log(variances), axis=2)
    return min(scores, key=scores.get), scores     # lowest wins
if method == "svm":
    margins = weights @ ((features - mean) / scale) + biases
    return max(scores, key=scores.get), scores     # highest wins
```

| Full-range macro-F1 | Fit 0.578 | GLRT 0.590 | **SVM 0.629** |
|---|---|---|---|

<div style="font-size:0.5em;line-height:1.35;opacity:0.92">GLRT: Gaussian model per class from calibration examples, score by likelihood. SVM: linear boundaries learned with hinge loss, one against rest. Calibration seeds are separate from every test capture. Note the score directions differ: lowest wins for GLRT, highest for SVM.</div>

<!--
SVM wins overall, but modestly. All three share the same front-end, so when counting fails at low SNR, all three fail together. The comparison isolates the classifier itself.
-->

---
layout: statement
---

# One thing blind can never know:

## the absolute rotation of the constellation.

Rotate QPSK by 90°: same cloud, permuted bit labels. So bits are reported in canonical phase, NMSE is phase-invariant, and no blind BER is claimed.

<!--
Without a known preamble or differential coding, absolute bit labels are unidentifiable in principle, not just in my implementation. So I do not report a bit error rate that cannot be known.
-->

---

# Experiment protocol

| | |
|---|---|
| SNR points | 15 values, −15 to +27 dB, step 3 dB |
| Trials | 30 independent captures per point (450 total) |
| Sources | 1–5, all four modulations, 3 interference bands |
| Threshold | tuned on separate calibration seeds → 6 dB |
| Metrics | count error, macro-F1, RMSE, NMSE, runtime; Wilson/95% intervals |
| Known wart | CLI default 3 dB; demos pass `--peak-threshold-db 6` |

<!--
Calibration and test data use different seeds, so tuning cannot memorize the test files. The threshold objective was mean absolute counting error. I list the CLI default problem myself; it is a one-line fix.
-->

---

# Results (measured, failures included)

<img src="/results.svg" class="h-74 mx-auto" />

Exact count from 6 dB up (30/30, Wilson interval 0.886–1.000) · SVM F1 = 1.0 at 21 and 24 dB · counting collapses below −6 dB, as the spectrum picture predicted.

<!--
At 6 dB and above, counting was exact in all 30 trials at every point. Below minus 6 dB the bumps sink into the noise floor and counting fails first, then classification follows. These are measured numbers, failures included.
-->

---

# Sensitivity and limits

Sensitivity (one factor at a time):
- Stronger interference hurts F1 and bandwidth, count often stays exact
- 16 samples/symbol is hard: exact count ≈0.70, F1 ≈0.462
- Longer captures improve bandwidth, cost runtime. Complexity $O(K N \log N)$

Limits I know:
- Declared samples-per-symbol; no blind clock recovery yet
- Separated sources assumed; overlapping carriers merge into one peak
- Rectangular pulse, flat channel; baseband offsets, not absolute RF

<!--
I list the limits myself. The first two are the scientific ones: symbol clock is given, and overlapping signals would merge in the spectrum. Both are future work, not hidden assumptions.
-->

---

# Next steps: GNU Radio or Simulink

Why: check my Python model against a standard tool.

- Same steps as blocks: random source → modulator → repeat → frequency shift → adder → noise → file
- Generate the same file, compare spectrum and statistics
- Then try root-raised-cosine instead of rectangular pulse
- Test on an unknown file from the instructor; fix the threshold default; clean the repo

Simulink is the alternative if the lab prefers it; blocks are similar.

<!--
If GNU Radio and my Python produce files with the same spectrum and statistics, the model is probably correct. GNU Radio also makes pulse shaping easy to change. The instructor file is the real independent test.
-->

---
layout: thanks
---

# Summary

- Generator: bits → symbols → repeat → carrier shift → add → interference + noise
- Receiver: count in frequency, isolate by mixing, fix spin and timing, classify
- SVM best of three classifiers; exact counting from 6 dB up
- Limits are known and listed; GNU Radio check is next

Thank you. Questions?

`github.com/rowyfol/communication-systems`

<!--
To summarize: the generator builds the model equation, the receiver undoes it, and the experiments measure where it works and where it breaks. Thank you, I am ready for questions, and I can run the demo live.
-->
