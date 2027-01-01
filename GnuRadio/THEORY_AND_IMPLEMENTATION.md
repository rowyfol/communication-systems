# From P006 Signal Theory to the Implemented Receiver

This note describes the assignment in `assignment/ilovepdf_split-range/Analog_Communications_68_Projects_Final_V3-20.pdf`. The central implementation is the file-based blind receiver in `src/rf_receiver/blind_receiver.py`, not the older pilot-assisted demonstration in `src/rf_receiver/old/receiver.py`.

## 1. Problem statement and what is known

The assignment asks for a program that receives a **synthetic IQ file** with known sample rate while the **number of sources and modulation types are unknown**. It calls for a PSD/source-count scan, parameter fitting, feature-based classification (GLRT/SVM are suggested), carrier estimation, demodulation, three-method comparison, and a scientific analysis.

For a complex-baseband capture, a useful model is

\[
 r[n] = \sum_{k=1}^{K} a_k x_k[n-d_k]
       e^{j(2\pi f_k n/F_s + \phi_k)} + v[n] + w[n],
 \qquad 1\le K\le5.
\]

- `r[n]` is the observed IQ sequence; it is the receiver's only signal input.
- `K` is the unknown number of sources.
- `x_k` is source `k`'s modulated baseband waveform.
- `f_k` is its carrier offset from the IQ/baseband center, not an absolute RF carrier.
- `a_k`, `d_k`, and `φ_k` are amplitude, sample timing, and phase.
- `v[n]` models the controlled band-limited interferer; `w[n]` is complex AWGN.
- `F_s` is supplied by file metadata or the command line.

The reproducible synthetic generator uses four supported classes (BPSK, QPSK, 8-PSK, 16-QAM), rectangular symbol pulses, and a common `samples_per_symbol` value. At defaults, `F_s=4 MHz`, `L=32`, and `R_s=F_s/L=125 ksymbols/s`. The assignment sheet only explicitly identifies sample rate, source count, and modulation as unknown. Accordingly, the current receiver treats `L` as a declared model setting; it does **not** claim to estimate an arbitrary unknown symbol clock. The project states this identifiability assumption rather than silently pretending it is known from any file.

### Identifiability limits

- IQ alone reveals frequency offsets relative to its digital center. Absolute RF frequency needs tuning/center-frequency metadata.
- Source count from a power spectrum is identifiable only when sources have sufficiently distinct spectral centers and adequate SNR. If sources overlap, the PSD may not contain enough evidence to separate them.
- A blind PSK/QAM constellation has rotational symmetry. Without a known preamble or differential coding, absolute bit labels can be ambiguous even when the modulation class is correct.

## 2. Why IQ and the spectrum are useful

A complex sample `r[n]=I[n]+jQ[n]` stores both quadratures. A frequency-shifted source appears as energy centered around its baseband offset. The PSD is the mean squared Fourier magnitude; the implementation averages windowed FFT periodograms (Welch's method) to reduce the variance of a single noisy periodogram:

\[
 \widehat P(f) = \frac{1}{J}\sum_{j=1}^{J}
 \frac{|\operatorname{FFT}\{w[n]r_j[n]\}|^2}
      {F_s\sum_n w[n]^2}.
\]

`estimate_power_spectrum()` in `blind_receiver.py` implements this with a Hann window and overlapping segments. `scan_sources()` smooths the PSD, integrates it over an approximate channel width, finds local maxima, rejects peaks near the robust background level, and enforces a minimum separation to suppress sidelobes. Each retained maximum gives a coarse center; a local power centroid refines the center and a smoothed 3-dB crossing estimates bandwidth.

The peak threshold is not selected by looking at final test labels. `tune_peak_threshold()` evaluates a small grid of thresholds on a separate calibration-seed family and chooses the value that minimizes mean absolute source-count error. The chosen value and calibration measurements are saved.

## 3. Separating and fitting a source

After a PSD center estimate `f̂_k`, the receiver mixes the source toward zero frequency:

\[
 y_k[n] = r[n]e^{-j2\pi\hat f_k n/F_s}.
\]

A cosine-tapered frequency mask keeps the source band and reduces energy from the other separated carriers. The receiver then estimates a fine residual carrier offset and timing. For the rectangular-pulse test model, many adjacent samples inside each symbol represent the same symbol; the within-symbol autocorrelation

\[
 C_L=\sum_{n\in\mathcal I}y[n+L]y^*[n]
\]

has phase approximately `2π Δf L/F_s`. `I` excludes pairs that cross symbol boundaries. This is more reliable than using all adjacent pairs, because a boundary contains data-dependent phase changes.

A second refinement uses a modulation-dependent data-cancelling moment. Raising M-PSK symbols to power M removes their data phase; square 16-QAM has a nonzero fourth moment that provides a weaker carrier-phase tone. The receiver applies a Hann window and zero-padded FFT to locate this narrow coherence peak, then searches a local frequency grid to refine the estimate. This avoids the sparse-grid failure mode that can occur when a long capture produces a very narrow coherence maximum. The sample-lag estimate remains a useful coarse initializer, especially when an interferer is present.

Timing is estimated from the periodic sample-to-sample difference energy of the rectangular pulse. After selecting the boundary phase, the receiver averages each `L`-sample block. This is a simple integrate-and-dump receiver and is appropriate to the synthetic rectangular pulse; it is not a general matched filter for arbitrary pulse shapes.

## 4. Three modulation classifiers

The code exposes three classifier methods in `classifiers.py`; all are run on the same separated source in a sweep.

### 4.1 Constellation-fit baseline

For each candidate modulation, rotate and power-normalize the symbols, calculate the nearest-ideal-constellation squared error, and add a model-complexity penalty:

\[
 J_m = \frac{1}{N}\sum_i \min_{c\in\mathcal C_m}|z_i-c|^2
       + \lambda\log_2|\mathcal C_m|.
\]

The lowest score wins. This approximates a Gaussian-noise likelihood rule but is vulnerable to low SNR, short captures, and model mismatch.

### 4.2 Moment-feature GLRT

`modulation_features()` extracts scale- and phase-robust radial moments and normalized phase moments. `_glrt_parameters()` builds class-conditional means and diagonal variances from a deterministic calibration seed family. The receiver evaluates a diagonal Gaussian negative log-likelihood (up to constants):

\[
 J_m = \sum_q \frac{(u_q-\mu_{m,q})^2}{\sigma^2_{m,q}}.
\]

The smallest score is selected. This is a transparent approximate GLRT, not a claim that the features are exactly Gaussian.

### 4.3 Linear SVM

The same feature vector is standardized using a separate deterministic synthetic training set. `_svm_parameters()` trains four one-vs-rest linear hinge-loss classifiers with stochastic gradient updates. The greatest class margin wins. The training seed family is fixed and separate from the test sweep.

### Demodulation and phase ambiguity

After classification, `best_phase_rotation()` selects the closest canonical phase and `demap_symbols()` makes hard decisions. Because the assignment receiver has no known preamble, rotations that map a constellation onto itself cannot be disambiguated from the capture alone. The receiver still emits bits, but absolute transmitted-bit BER is not a defensible blind metric unless a pilot, differential coding, or another phase-reference rule is added.

## 5. Evaluation measures

The evaluator reads generated labels separately from the receiver. `load_iq()` never returns those labels; the receiver function accepts only samples and declared signal settings. The generated truth supports quantitative evaluation of the algorithms without leaking labels into their decisions.

- **Source-count absolute error:** `|K̂-K|`; exact count rate is also reported.
- **Modulation accuracy and macro-F1:** calculated over frequency-matched sources and the four modulation classes.
- **Carrier RMSE:**
  \[
   \mathrm{RMSE}_f=\sqrt{\frac{1}{M}\sum_{k=1}^M(\hat f_k-f_k)^2}.
  \]
- **3-dB bandwidth RMSE:** same expression for estimated versus generated 3-dB bandwidth.
- **Phase-invariant NMSE:** squared complex-symbol error normalized by reference power after accounting only for the finite rotational symmetry of the modulation. This does not alter receiver decisions; it excludes a global phase ambiguity that is not identifiable without a phase reference.
- **Processing time:** wall-clock time for one blind analysis call, recorded per method/trial.
- **Uncertainty:** Wilson intervals for exact source-count success; 95% normal intervals for mean metrics across independent trials.

The main report does not present a blind bit-error rate as if phase ambiguity had been resolved. The earlier pilot-assisted `metrics.evaluate()` remains only for the retained regression baseline.

## 6. Experiment design and fair comparison

The default sweep uses 15 SNR values from -15 to +27 dB with 3 dB steps and 30 independent trials per SNR. Source counts cycle through 1, 2, 3, 4, and 5; modulation combinations cover all four types; the selected interference region cycles across three bands. Each of the three classifiers sees the same generated IQ capture for a given trial. Random seeds and settings are stored in every trial row.

Five one-factor-at-a-time sensitivity families vary SNR, source count, interference power, samples per symbol, and symbol count. The full run writes per-trial CSV and JSON, grouped means/confidence intervals, a raw IQ example, and plots. The exact instructor-provided hidden captures were not present in the supplied assignment folder; they can be passed to `experiment analyze` but have not been scored here.

## 7. Walk one file through the code

```text
experiment.main()
  ├─ generate → synthetic.save_record() → synthetic.generate_record()
  ├─ analyze → iqio.load_iq() → blind_receiver.analyze_iq()
  │    ├─ estimate_power_spectrum() → scan_sources()
  │    ├─ _bandpass_one_source() → CFO fit → timing fit → symbol averages
  │    ├─ classifiers.classify_modulation() → best_phase_rotation()
  │    └─ modulation.demap_symbols()
  ├─ sweep → tune_peak_threshold() → _one_trial() → evaluate_blind_trial()
  └─ sensitivity → one-factor trial groups → CSV summaries
```

The source-level flow is intentionally modular: the experiment runner creates data and calls the receiver, while the receiver is a separate function that does not get the generated truth object.

## 8. Complexity and limitations

For `N` input samples, Welch PSD is approximately `O(J N_F log N_F)` for `J` overlapping FFT segments; source filtering uses FFTs and is `O(N log N)` per detected source; nearest-constellation fit is approximately `O(P M C)` where `P` is candidate phase count, `M` symbol count, and `C` the largest constellation size (16); feature GLRT/SVM inference is `O(dC)` for feature dimension `d=6` and four classes. Working memory is linear in capture length because several complex arrays and a PSD are held during offline processing.

The method is a controlled research baseline. It does not yet estimate an unknown samples-per-symbol value, handle overlapping/co-channel sources, model fading/multipath, use an SDR, or resolve blind phase ambiguity. Those are explicit limitations rather than hidden claims.

## 9. References from the assignment handbook

- Stanford EE179, *Analog and Digital Communication Systems* and Lab Outline: `https://web.stanford.edu/class/ee179/` and `https://web.stanford.edu/class/ee179/LabOutline.html`.
- Stanford EE264, *Digital Signal Processing*: `https://web.stanford.edu/class/ee264/`.
- MIT 16.36, *Communication Systems Engineering*: `https://ocw.mit.edu/courses/16-36-communication-systems-engineering-spring-2009/`.
- MathWorks, Signal Processing in Simulink: `https://www.mathworks.com/help/simulink/signal-processing-and-communications.html`.
- MathWorks, DSP System Toolbox: `https://www.mathworks.com/help/dsp/`.
- MathWorks, Optimization Toolbox: `https://www.mathworks.com/help/optim/getting-started-with-optimization-toolbox.html`.
