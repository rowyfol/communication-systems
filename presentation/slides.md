---
title: P006 — Progress Report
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
Hello. This is my progress report for project P006. First I explain what the project is. Then I explain the part I worked on most: how I generate the test IQ files with synthetic.py. At the end, my plan for GNU Radio or Simulink.
-->

---
layout: toc
---

# Table of Contents

<ol>
  <li>What is this project?
    <ol><li class="gray">Known and unknown, where I am now</li></ol>
  </li>
  <li>Why generate signals in Python?
    <ol><li class="gray">Test files with known answers</li></ol>
  </li>
  <li>synthetic.py, step by step
    <ol><li class="gray">Bits, symbols, carrier shift, interference, noise</li></ol>
  </li>
  <li>Next steps
    <ol><li class="gray">GNU Radio or Simulink plan</li></ol>
  </li>
</ol>

<!--
This is the plan for tonight. First the project, then why I generate signals, then the generator code step by step, and at the end my next steps.
-->

---

# What is this project?

- The program receives one IQ file
- Inside the file there are 1 to 5 signals mixed together
- Each signal has its own carrier frequency and modulation
- The program does not know these values
- It must estimate them from the file only

Modulations in this project: BPSK, QPSK, 8-PSK, 16-QAM

<!--
The main idea is simple. We have a file with complex samples. More than one transmitter can be inside it. The program should find how many signals there are, where they are in frequency, and which modulation each one uses. This is why it is called blind analysis: these values are not given to the program.
-->

---

# What is known and what is not

| Known to the program | Not known |
|---|---|
| IQ samples | number of signals (1–5) |
| sample rate, 4 MHz | carrier frequency of each signal |
| samples per symbol, 32 | modulation of each signal |
| | phase, timing, and the bits |

Output for each signal: carrier offset, bandwidth, modulation, bits

<!--
Only three things are given. Everything else must be estimated. Samples per symbol is given, so the symbol rate is 4 MHz divided by 32, which is 125 kilosymbols per second. I use this number many times in the code.
-->

---

# Where I am now

Done so far:

- `synthetic.py` — generates test IQ files with known answers
- first version of the receiver in `blind_receiver.py`
- three modulation classifiers, compared in experiments
- unit tests

Tonight I explain the generator, because everything else depends on it.
If the test files are wrong, all results are wrong.

<!--
This is my progress. Tonight I do not explain all of it. I explain the generator in detail, because the receiver and the experiments both use these files. If the generator has a mistake, then my results mean nothing. So this part must be correct first.
-->

---
layout: section
---

# Why generate signals in Python?

<!--
First, why do I generate the signals myself instead of using a real recording?
-->

---

# Why synthetic signals?

- I do not have a real recording with known answers
- With my own generator, I know the correct answer for every file
- So I can measure the error of the receiver
- I can change one thing at a time: SNR, number of signals, modulation
- Same seed = same file, so results can be repeated

<!--
For testing I need files where I know the truth. For example, I generate a file with three signals and I know their frequencies and modulations. Then the receiver runs on the file, and I compare its output with the truth. The seed makes the random parts repeatable, so another person can generate the same file.
-->

---

# The generator in one picture

```mermaid
flowchart LR
    A[random bits] --> B[map to symbols]
    B --> C[repeat each symbol<br/>32 times]
    C --> D[shift to carrier<br/>frequency]
    D --> E[add all signals]
    E --> F[add interference<br/>and noise]
    F --> G[IQ file]
```

This is `generate_record()` in `src/rf_receiver/synthetic.py`.

<!--
This is the whole generator. For each signal: random bits, bits become symbols, each symbol is repeated 32 times, then the signal is shifted to its carrier frequency. After that, all signals are added together, and finally interference and noise are added. Now I explain each step with the code.
-->

---

# Settings: `SyntheticConfig`

```python {|1-4|5-7|8-9}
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

`frozen=True` = settings cannot change during a run.

<div style="font-size:0.58em;line-height:1.35;opacity:0.92">Reading it line by line: 4 million samples per second · 32 samples make one symbol · 4096 symbols per signal · 2 signals in the file · signal 15 dB stronger than noise · `seed` = starting number for randomness (same seed → same file) · interference placed in band 1 (the middle).</div>

<!--
All settings are in one dataclass. Sample rate 4 megahertz, 32 samples per symbol, 4096 symbols per signal. Source count is between 1 and 5, the code checks this. SNR and seed are also settings, because in experiments I change them many times.
-->

---
layout: section
---

# Step 1 — Bits become symbols

<!--
Step one. How bits become symbols.
-->

---

# Theory: modulation

- A symbol is one point in the complex plane
- BPSK: 2 points, 1 bit per symbol
- QPSK: 4 points, 2 bits per symbol
- 8-PSK: 8 points on a circle, 3 bits
- 16-QAM: 16 points in a grid, 4 bits

More points = more bits, but points are closer, so noise hurts more.

<!--
In digital modulation we do not send bits one by one. We group bits and send one symbol. QPSK groups 2 bits, so it has 4 points. 16-QAM groups 4 bits and has 16 points. The price is that the points are closer to each other, so the same noise causes more errors.
-->

---

# The four constellations

<img src="/constellations.svg" class="h-76 mx-auto" />

Top: clean symbols. Bottom: same symbols with noise. Red: ideal points.

<!--
This figure shows the four constellations. In the top row there is almost no noise, so points are close to the ideal red points. In the bottom row noise is stronger. You can see 16-QAM suffers most, because its points are close.
-->

---

# Code: bits and mapping

`synthetic.py` lines 112–114, `modulation.py` lines 84–86

```python {|1-3|4-6}
width = bits_per_symbol(modulation)          # QPSK -> 2
bits = rng.integers(0, 2, size=symbol_count * width)
symbols = map_bits(bits, modulation)

groups = bit_array.reshape(-1, width)        # group the bits
labels = groups @ (1 << np.arange(width - 1, -1, -1))
return points[labels]                        # pick the points
```

Example: QPSK, bits `1 0` → label 2 → third constellation point.

<div style="font-size:0.58em;line-height:1.35;opacity:0.92">Line by line: `width` = bits in one symbol (QPSK: 2) · `rng.integers(0, 2, ...)` = random 0s and 1s · `reshape(-1, width)` = cut the long bit list into small groups · `@` = multiply each group by powers of two, so bits become a number · `points[labels]` = take the constellation point with that number.</div>

<!--
First I ask how many bits one symbol carries. Then I generate random bits. In map_bits, bits are grouped, each group becomes a number, and that number selects a point from the constellation table. For QPSK the bits 1 and 0 make the number 2, so we take point number 2.
-->

---
layout: section
---

# Step 2 — Symbols become a signal

<!--
Step two. Symbols become a time signal.
-->

---

# Pulse shaping: repeat each symbol

```python
pulse = np.repeat(symbols, samples_per_symbol)
```

- Each symbol value is held for 32 samples: `[a, b]` → `[a, a, a, ..., b, b, b, ...]`
- This is a rectangular pulse
- Simple, and the receiver can average the 32 samples later

4096 symbols × 32 = 131,072 samples per signal.

<div style="font-size:0.58em;line-height:1.35;opacity:0.92">Why repeat at all? The file contains samples, not symbols. Each symbol must fill its 32 sample positions.</div>

<!--
The symbol rate is lower than the sample rate. One symbol lasts 32 samples. In my generator I simply repeat the same value 32 times. This is a rectangular pulse. It is the simplest choice. Later, in GNU Radio, I can try a root-raised-cosine filter instead and compare.
-->

---

# Shift to the carrier frequency

Multiply by a complex exponential → signal moves in frequency: $x[n]\,e^{j(2\pi f_c n/F_s+\varphi)}$

```python {|1-3|4-6}
timing_offset = int(rng.integers(0, samples_per_symbol))
phase_rad = float(rng.uniform(-np.pi, np.pi))
carrier_hz = float(anchor_hz + rng.uniform(-35_000.0, 35_000.0))
gain = float(rng.uniform(0.75, 1.25))
source[timing_offset:stop] = gain * pulse * np.exp(
    1j * (2.0 * np.pi * carrier_hz
          * sample_index[...] / Fs + phase_rad))
```

<div style="font-size:0.58em;line-height:1.35;opacity:0.92">Line by line: `timing_offset` = signal starts a few samples late · `phase_rad` = starting angle of the wave · `carrier_hz` = anchor + small random shift (`rng.uniform(a,b)` = random number between a and b) · `gain` = volume, 0.75–1.25 · last line puts the signal into the empty array, multiplied by the rotating exponential — that rotation moves it to the carrier. `1j` is Python's imaginary unit.</div>

<!--
This is the most important line in the file. Anchor means a fixed starting point. Uniform means every value in the range is equally likely. So the carrier is near the anchor, but never exactly on it. Multiplying by e to the power j 2 pi f n over Fs moves the signal to frequency f. Before that, I choose random values: timing offset, phase, exact carrier near an anchor frequency, and gain. These random values make the test realistic, because the receiver does not know them.
-->

---

# Add all signals together

```python
combined += source
```

- The loop runs once per signal (1 to 5 times)
- Carriers are chosen from anchors: −1.5, −0.75, 0, +0.75, +1.5 MHz
- Anchors keep signals separated in frequency, like channels on a radio
<div style="font-size:0.58em;line-height:1.35;opacity:0.92">`combined += source` = add this signal sample-by-sample into the mix. `rng.choice(..., replace=False)` = pick anchors randomly, each at most once.</div>
- Small random shift (±35 kHz) so the receiver cannot memorize positions

<!--
After each signal is made, I add it to the combined signal. This is what happens in the air: signals add together. The anchor frequencies keep the signals separated. But I add a small random shift, so the exact carrier is never exactly on the anchor.
-->

---
layout: section
---

# Step 3 — Interference and noise

<!--
Step three. Making the file difficult, in a controlled way.
-->

---

# Interference

```python {|1-3|4-5}
jammer = _band_limited_noise(rng, sample_count, Fs, center,
                             bandwidth_hz=symbol_rate_hz * 0.35)
jammer_power = individual_powers[target] * 10.0 ** (ISR_db / 10.0)
combined += jammer * np.sqrt(jammer_power)
```

- Noise only in a small band, placed on top of one signal
- Default power: 15 dB below that signal
- It tests if the receiver still works with a nearby interferer
<div style="font-size:0.58em;line-height:1.35;opacity:0.92">Line by line: make noise, keep only a narrow band (FFT, delete outside the band, inverse FFT) · `10 ** (dB/10)` turns decibels back into a power ratio · `sqrt` because power = amplitude squared.</div>

<!--
Interference is different from normal noise. It is concentrated in one frequency band, on top of one of the signals. I make it by filtering white noise in the frequency domain. Its power is set relative to the target signal, by default 15 dB below it.
-->

---

# AWGN and SNR

```python {|1-2|3-5}
noise_power = total_signal_power / (10.0 ** (config.snr_db / 10.0))
awgn = np.sqrt(noise_power / 2.0) * (
    rng.standard_normal(sample_count)
    + 1j * rng.standard_normal(sample_count))
combined += awgn
```

- SNR sets noise power relative to signal power
- Noise power is split between I and Q, so `/ 2.0`
- In experiments I sweep SNR from −15 dB to +27 dB

<div style="font-size:0.58em;line-height:1.35;opacity:0.92">Line by line: noise power = signal power ÷ SNR ratio · `standard_normal` = bell-curve random numbers, mean 0 · real part = I, imaginary part = Q · `sqrt(noise_power/2)` scales noise to exactly the wanted power.</div>

<!--
SNR is signal power divided by noise power. From the SNR value I calculate the noise power. The noise is complex, with a real part and an imaginary part, so each part gets half of the power. That is the reason for dividing by two.
-->

---

# Saving the file, and the truth

```python
samples, truth = generate_record(config, modulations)
write_iq_npz(path, samples, config.sample_rate_hz, truth)
```

- File = IQ samples + sample rate. `truth` = real answers, saved only for scoring; receiver never sees it

```bash
python -m rf_receiver.experiment generate \
  --output results/synthetic/demo.npz \
  --sources 3 --snr-db 15 --seed 42 \
  --modulations BPSK QPSK 16QAM --csv
```

<div style="font-size:0.58em;line-height:1.35;opacity:0.92">Flags: `--sources` how many signals · `--snr-db` noise level · `--seed` which random file · `--csv` also save i,q as text. `.npz` = NumPy file with arrays inside.</div>

<!--
At the end I save the IQ samples. I also save the truth, but only for scoring the experiments. The important point: when the receiver loads the file, it gets only the samples and the sample rate. It does not see the truth. With this command I can generate a demo file with three signals.
-->

---
layout: section
---

# Next steps

<!--
Last part. What I plan to do next.
-->

---

# Plan: GNU Radio or Simulink

Why: check my Python model against a standard tool.

GNU Radio plan:
- Same blocks as a flowgraph: random source → constellation modulator
  → repeat/interpolation → frequency shift → adder → noise → file sink
- Generate the same test file and compare spectrum and statistics
- Then try root-raised-cosine pulse shaping instead of rectangular

Simulink is the alternative if the lab prefers it; blocks are similar.

<!--
Next I want to build the same generator in GNU Radio. Each Python step becomes a block. If both tools produce files with the same spectrum and statistics, my model is probably correct. GNU Radio also makes it easy to change the pulse shaping filter. If the lab prefers Simulink, the same blocks exist there.
-->

---

# Other next steps

- Test the receiver on an unknown file from the instructor
- Fix small issues I already know, for example a default threshold value
- More figures in the report
- Clean the repository folders

<!--
These are the other items on my list. The most important one is testing with a file I did not generate myself, because my own files can hide my own mistakes.
-->

---
layout: thanks
---

# Summary

- Project: estimate signals inside an IQ file, without being told the answers
- Tonight: how I generate test files with `synthetic.py`
  - bits → symbols → repeat → frequency shift → add → noise
- Next: same generator in GNU Radio, compare, then improve pulse shaping

Thank you. Questions?

<!--
To summarize: the project is blind estimation of signals in an IQ file. Tonight I explained the generator step by step. Next I will rebuild it in GNU Radio and compare. Thank you, I am ready for questions.
-->
