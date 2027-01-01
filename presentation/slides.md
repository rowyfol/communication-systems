---
title: P006 — The Blind Receiver
titleTemplate: '[Communication Systems] %s'
lineNumbers: true
theme: '@peacock0803sz/theme-watercolors'
presenter: dev
aspectRatio: 16/9
layout: cover
---

# P006: The Blind Receiver

## Finding transmitters it was never told about

Ashkan Namjoo · Communication Systems 1

<!--
Hello. Tonight I will not present the whole project. I will present one part properly: the receiver. How it takes an IQ file and finds the transmitters inside it, without being told how many there are or what modulation they use.
-->

---
layout: toc
---

# Tonight, in four steps

<ol>
  <li>The problem
    <ol><li class="gray">What is known, what is unknown, the model</li></ol>
  </li>
  <li>Count the sources
    <ol><li class="gray">Welch PSD and peak detection</li></ol>
  </li>
  <li>Isolate and clean one source
    <ol><li class="gray">Mixing, carrier-offset and timing fit</li></ol>
  </li>
  <li>Name the modulation
    <ol><li class="gray">Three classifiers, results, limits</li></ol>
  </li>
</ol>

<!--
Four steps. The generator, the experiment runner and the report exist, but tonight is about the receiver itself, with the real code.
-->

---
layout: section
---

# The problem

## One file in. Unknowns out.

<!--
First the problem, in two slides. Then code.
-->

---
layout: statement
---

## The receiver gets a file of complex numbers...

# ...but nobody tells it how many transmitters made them.

<!--
A normal receiver knows the modulation and just demodulates. Here even the number of sources is unknown, between one and five. That is what blind means in this project.
-->

---

# Known vs. unknown

| | |
|---|---|
| **Known** | IQ samples, sample rate `Fs = 4 MHz` |
| **Assumed** (declared) | 32 samples per symbol, rectangular pulses |
| **Unknown** | number of sources `K` (1–5), carrier offsets |
| **Unknown** | modulation per source: BPSK, QPSK, 8-PSK, 16-QAM |
| **Unknown** | phase, timing, the bits |
| **Output** | per source: carrier offset, bandwidth, modulation, bits |

<!--
Known, assumed, unknown. I am honest about the assumed row: samples per symbol is given, the receiver does not estimate the symbol clock. That is a limitation, and I will return to it at the end.
-->

---

# The signal model

$$ r[n] = \sum_{k=1}^{K} a_k\, x_k[n-d_k]\, e^{j(2\pi f_k n/F_s + \varphi_k)} + v[n] + w[n] $$

- `e^{j2πf_k n/Fs}` — this exponential **is** the frequency shift.
  It parks source *k* at offset `f_k`, like a station on a radio dial
- `a_k, d_k, φ_k` — gain, timing, phase. Unknown
- `v[n]` — band-limited interferer · `w[n]` — AWGN
- Symbol rate `Rs = Fs/32 = 125 ksym/s` — remember this number

<!--
Every term is something the receiver must undo. The exponential is the key: multiplying by it in time moves the signal in frequency. So sources sit at different places in the spectrum. The whole design follows from that picture.
-->

---

# The receiver on one slide

```mermaid
flowchart LR
    A[IQ file] --> B[Welch PSD]
    B --> C[Count peaks]
    C --> D[Mix to baseband<br/>+ filter]
    D --> E[CFO + timing fit]
    E --> F[Average per symbol]
    F --> G[Classify]
    G --> H[Bits]
```

All of it in `src/rf_receiver/blind_receiver.py`, entry `analyze_iq()`.
Test signals come from a generator; its labels never reach the receiver.

<!--
The map for tonight. Spectrum first, because counting is a frequency question. Then per source: shift to zero, filter, fix spin and timing, average, classify, demap. One sentence about the generator: it makes test captures and keeps the truth for scoring only; the loader does not pass labels to the receiver.
-->

---
layout: section
---

# Step 1 — Count the sources

## Welch PSD, then peaks above a robust floor

<!--
Step one. How many transmitters, and roughly where.
-->

---

# Why Welch, not one FFT?

One FFT of a noisy capture: every bin jumps randomly.
Real peaks drown in fake ones.

**Welch:** chop into overlapping segments, FFT each, average the power.

$$ \hat P(f) = \frac{1}{J}\sum_{j=1}^{J} \frac{|\mathrm{FFT}\{w[n]\,r_j[n]\}|^2}{F_s \sum_n w[n]^2} $$

- Noise fluctuations **average down**
- Real sources are in every segment, same frequency — they **survive**

<!--
Averaging does not remove noise power; it removes the randomness of the estimate. The floor becomes smooth and the bumps become visible. The window is Hann, against spectral leakage.
-->

---

# In code — `estimate_power_spectrum()`

`blind_receiver.py` · lines 60–90

```python {|1-3|4-7|8-9}
step = max(1, segment_length // 2)          # 50% overlap
window = np.hanning(segment_length)
normalization = sample_rate_hz * np.sum(window**2)
for start in range(0, values.size - segment_length + 1, step):
    block = values[start : start + segment_length]
    spectrum = np.fft.fftshift(
        np.fft.fft(block * window, n=fft_size))
    power = np.abs(spectrum) ** 2 / normalization
    accumulated = power if accumulated is None \
        else accumulated + power
psd = accumulated / segment_count
```

<!--
Segment 8192 samples, half overlap. Window, FFT, square, accumulate, average. That loop is Welch's method. NumPy only.
-->

---

# What the spectrum looks like

<img src="/psd.svg" class="h-78 mx-auto" />

Three sources, three bumps. At −9 dB they sink into the floor.

<!--
Simulation to show the idea. At 15 dB, three clear bumps. At minus 9 dB the same sources are under the noise. Remember this when we see results: low-SNR failure starts here, at counting.
-->

---

# From bumps to a count — `scan_sources()`

`blind_receiver.py` · lines 99–166

```python {|1-4|5-7|8-10}
smooth = np.convolve(psd, np.ones(smoothing_bins)
                     / smoothing_bins, "same")
integrated = np.convolve(smooth, np.ones(integration_bins), "same")
log_integrated = 10.0 * np.log10(np.maximum(integrated, tiny))
baseline_db = float(np.percentile(log_integrated, 35.0))
peak_indices = _local_maxima(log_integrated)
peak_indices = peak_indices[log_integrated[peak_indices]
                            >= baseline_db + peak_excess_db]
minimum_separation_hz = max(3.0 * symbol_rate_hz, 0.012 * Fs)
ranked = sorted(peak_indices,
                key=lambda i: log_integrated[i], reverse=True)
# strongest first; reject peaks too close to a taken one; at most 5
```

<!--
Smooth, then integrate over about two symbol-rates of bandwidth, because a source spreads power over that width. Floor from a percentile, not the mean, so sources do not raise their own floor. Peaks above floor plus threshold, strongest first, minimum separation so sidelobes are not counted as sources. The threshold itself was tuned on separate calibration data: 6 dB.
-->

---

# Coarse carrier + 3-dB bandwidth

For each surviving peak:

- **Center:** power-weighted centroid of the bump
  — finer than the peak bin alone
- **Width:** walk left/right until power halves
  — that distance *is* the 3-dB bandwidth

```python
half_power = peak_power / (10.0 ** (3.0 / 10.0))
while smooth[left_edge - 1] >= half_power:  left_edge -= 1
while smooth[right_edge + 1] >= half_power: right_edge += 1
```

<!--
Centroid uses the shape of the bump. Bandwidth is the definition applied literally: half power is minus 3 dB, walk down both sides until you reach it.
-->

---
layout: section
---

# Step 2 — Isolate and clean one source

## Mix it home to zero. Fix its spin. Find its boundaries.

<!--
Counting done. Now per source, three fixes.
-->

---

# Mix to baseband, then filter

`_bandpass_one_source()` · lines 169–186

```python {|1-2|3-5|6-7}
downconverted = values * np.exp(-2j * np.pi * center_hz
                                * sample_index / sample_rate_hz)
frequencies = np.fft.fftfreq(values.size, d=1.0 / sample_rate_hz)
cutoff = min(2.60 * symbol_rate_hz, 0.45 * sample_rate_hz)
mask[distance >= cutoff + transition] = 0.0
mask[taper] = 0.5 * (1.0 + np.cos(
    np.pi * (distance[taper] - cutoff) / transition))
return np.fft.ifft(np.fft.fft(downconverted) * mask)
```

- Multiply by the **inverse** exponential → source moves to 0 Hz
- Cosine-tapered mask keeps ±2.6 symbol-rates, deletes neighbours

<!--
The model equation run backwards. Generator multiplied by e to the plus j; we multiply by e to the minus j with our estimated carrier. Source lands at zero, neighbours land far away, low-pass mask deletes them. Tapered edge, because a hard frequency cut rings in time.
-->

---

# The constellation still spins

Carrier estimate is close, not exact. Leftover error Δf rotates
every symbol a little more than the previous one.

**Trick:** inside one symbol, the data does not change.
Compare samples a short lag apart — only the spin differs.

$$ C = \sum_n y[n]\,y^*[n-\text{lag}], \qquad
   \angle C \approx 2\pi \Delta f \cdot \text{lag} / F_s $$

Boundary-crossing pairs are **excluded** — they carry a data jump.

<!--
Phase grows linearly with time when carrier is off. Inside a symbol the value is constant, so phase difference over a lag is pure spin. Average over the capture, noise cancels. Boundary pairs are poison and the code guards them out.
-->

---

# In code — `_estimate_residual_cfo()`

`blind_receiver.py` · lines 189–214

```python {|1-4|5-7|8-9}
lag = max(1, samples_per_symbol // 4)
indices = np.arange(lag, values.size)
phase_in_symbol = (indices - timing_offset) % samples_per_symbol
valid = (phase_in_symbol >= guard) & \
        (phase_in_symbol + lag <= samples_per_symbol - guard)
correlation = np.sum(values[indices[valid]]
                     * np.conjugate(values[indices[valid] - lag]))
return float(np.angle(correlation) * Fs / (2.0 * np.pi * lag))
```

Second refinement: raise symbols to a power that **erases the data**
(M-th power for M-PSK, 4th moment for 16-QAM), find the leftover tone.

<!--
Lag is 8 samples, quarter symbol. Valid mask keeps pairs safely inside a symbol. One line converts correlation angle to hertz. Then a finer stage: fourth power maps all QPSK points to one place, data disappears, only the spin tone remains at four times delta f. Sharp estimate.
-->

---

# Timing, then one number per symbol

```python {|1-4|5-7}
# boundaries are where consecutive samples jump most
differences = np.abs(values[1:] - values[:-1]) ** 2
phases = np.arange(1, values.size) % samples_per_symbol
energy_by_phase = np.bincount(phases, weights=differences, ...)
timing_offset = int(np.argmax(energy_by_phase))

# integrate-and-dump: average each 32-sample block
blocks = values[start : start + usable * L].reshape(-1, L)
symbols = np.mean(blocks, axis=1)
```

- Averaging 32 samples = matched filter for the rectangular pulse
- Noise power drops ~32×; symbol value stays

<!--
Inside a symbol samples are almost equal; at a boundary the value jumps. Sum squared differences by position in the symbol period; the maximum is the boundary. Then block-average. That average is the matched filter for a rectangular pulse, and free noise reduction.
-->

---
layout: section
---

# Step 3 — Name the modulation

## Same symbols in. Three judges.

<!--
Clean symbols per source. Which cloud is it? Three methods, compared fairly.
-->

---

# The four clouds

<img src="/constellations.svg" class="h-76 mx-auto" />

More points = more bits per symbol, points closer together.

<!--
BPSK two points one bit, QPSK four points two bits, 8-PSK eight on a circle three bits, 16-QAM grid four bits. Bottom row with noise. Classification: which cloud shape, unknown rotation, unknown scale.
-->

---

# Method 1 — Constellation fit

$$ J_m = \frac{1}{N}\sum_i \min_{c \in \mathcal{C}_m} |z_i - c|^2
       + 0.01 \log_2 |\mathcal{C}_m| $$

```python
for phase in candidate_phases:            # search rotation
    rotated = normalized * np.exp(-1j * phase)
    distances = np.abs(rotated[:, None] - points[None, :]) ** 2
    error = float(np.mean(np.min(distances, axis=1)))
scores[modulation] = best_error + 0.01 * np.log2(points.size)
return min(scores, key=scores.get), scores
```

Penalty term: 16-QAM has points everywhere and would fake-fit anything.

<!--
Most direct method: which ideal constellation, at its best rotation, sits closest to the points? The log penalty charges denser constellations for their flexibility. Lowest score wins.
-->

---

# Six features for methods 2 and 3

`modulation_features()` · `classifiers.py` lines 15–34

```python {|1-3|4-8}
normalized = values / np.sqrt(np.mean(np.abs(values) ** 2))
magnitude = np.abs(normalized)
phase_only = normalized / np.maximum(magnitude, 1e-8)
radial = [np.mean(magnitude**4), np.mean(magnitude**6)]
phase_moments = [abs(np.mean(phase_only**2)),
                 abs(np.mean(phase_only**4)),
                 abs(np.mean(phase_only**8)),
                 abs(np.mean(phase_only**16))]
return np.asarray([*radial, *phase_moments])
```

- Radial: PSK = **one ring** · 16-QAM = **three radii**
- Phase: `|E[e^{jMθ}]|` lights up when points repeat every `2π/M`

<!--
Summarize the cloud in six numbers. Radial moments separate QAM from PSK. Phase moments: BPSK lights up M=2, QPSK M=4, 8-PSK M=8. Normalization makes features blind to gain and rotation, which we do not know.
-->

---

# GLRT vs. SVM

```python {|1-5|6-10}
if method == "glrt":
    means, variances = _glrt_parameters()   # calibration examples
    likelihood = np.sum((features - means)**2 / variances
                        + np.log(variances), axis=2)
    return min(scores, key=scores.get), scores     # lowest wins
if method == "svm":
    mean, scale, weights, biases = _svm_parameters()
    margins = weights @ ((features - mean) / scale) + biases
    return max(scores, key=scores.get), scores     # highest wins
```

Calibration seeds are **separate** from every test capture.

<!--
GLRT: Gaussian model per class, score by likelihood. SVM: learned linear boundaries, hinge loss, one against rest. Score directions differ; that is a real trap in this code. Both calibrated on seeds the tests never use.
-->

---

# Honest comparison

| | Fit | GLRT | SVM |
|---|---|---|---|
| Idea | nearest points | Gaussian features | learned boundaries |
| Training | none | calibration | calibration |
| Full-range macro-F1 | 0.578 | 0.590 | **0.629** |
| Weakness | dense clouds fake-fit | features not Gaussian | linear only |

Identical symbols to all three, every trial. Only the judge changes.

<!--
SVM wins overall, modestly. All three share the front-end, so when counting fails, all fail together. The comparison isolates the classifier.
-->

---
layout: statement
---

# One thing blind can never know:

## the absolute rotation of the constellation.

So: bits in canonical phase, **phase-invariant NMSE**, no blind BER claim.

<!--
Rotate QPSK by 90 degrees: same cloud, permuted bit labels. Unidentifiable without preamble or differential coding, in principle. So we do not report a bit error rate we cannot know. NMSE removes only that symmetry.
-->

---

# Results (measured, failures included)

<img src="/results.svg" class="h-74 mx-auto" />

15 SNR points × 30 trials · exact count from 6 dB · F1 = 1.0 at 21–24 dB

<!--
Protocol in one line: 450 captures, three judges each. Counting exact from 6 dB up, thirty of thirty, Wilson interval 0.886 to 1. Below minus 6 dB counting collapses, as the spectrum picture predicted.
-->

---

# Limits and next steps

**Limits I know:**
- Declared samples-per-symbol; no blind clock recovery yet
- Separated sources assumed; overlapping carriers merge
- Rectangular pulse, flat channel; baseband offsets, not absolute RF
- `analyze` CLI default threshold 3 dB vs. calibrated 6 dB — fix pending

**Next:** fix that default · instructor unknown-file test ·
report figures + identity fields · repo cleanup

<!--
I list these myself. First two are the scientific limits. The threshold default is a one-line fix with real effect. Then the independent instructor file, and submission hygiene.
-->

---
layout: statement
---

# Summary

## Count in frequency. Isolate by mixing. Fix the spin. Name the cloud.

<!--
One line to remember. Thank you. I can open any function we discussed, or run the demo: generate a capture, analyze it blind, run the tests.
-->

---
layout: thanks
---

# Questions?

`github.com/rowyfol/communication-systems`

<!--
Questions welcome.
-->


<style>
.slidev-code { font-size: 0.82em !important; line-height: 1.45 !important; }
</style>
