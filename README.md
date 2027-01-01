# P006 — Analysis and Reverse Engineering of Synthetic RF Signals

This project implements the **P006 assignment sheet** in `ilovepdf_split-range/Analog_Communications_68_Projects_Final_V3-20.pdf`, with the common experiment and submission rules in `Analog_Communications_68_Projects_Final_V3-1-11.pdf`.

The main task is now an **IQ-file receiver**, not a transmitter-assisted decoder. Given complex IQ samples, their sample rate, and the declared samples-per-symbol setting, the receiver estimates how many separated sources are present (up to five), estimates their baseband carrier offsets and 3-dB bandwidths, identifies BPSK/QPSK/8-PSK/16-QAM, and produces demodulated bits. It does not receive source labels, original bits, a frame object, or a known preamble.

> **Important scope and assumptions:** This is an offline complex-baseband simulation, not an SDR capture. The supplied assignment sheet says the sample rate is known and source count/modulation are unknown. The current receiver also assumes the synthetic waveform's rectangular pulse and samples-per-symbol value (default 32; 125 ksymbols/s at the default 4 MHz sample rate). It assumes the sources are sufficiently separated in frequency for PSD peak detection and filtering. It reports frequency offsets relative to the IQ/baseband center; an absolute RF carrier cannot be recovered without center-frequency metadata.

## Processing architecture

```mermaid
flowchart LR
    A[Synthetic or instructor IQ file] --> B[Welch PSD and peak count]
    B --> C[Carrier, bandwidth, CFO and timing fit]
    C --> D[Constellation fit, moment GLRT or linear SVM]
    D --> E[Hard demodulation and analysis report]
```

`results/architecture.png` is the generated block diagram. The receiver API is `analyze_iq(samples, sample_rate_hz, samples_per_symbol, classifier, peak_threshold_db)` in `src/rf_receiver/blind_receiver.py`.

## Install and run

Python 3.10+ is required. The project uses NumPy and Matplotlib; tests use pytest.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\\Scripts\\activate
python -m pip install -e ".[dev]"
```

Create a three-source example IQ file and a readable raw-IQ CSV companion:

```bash
python -m rf_receiver.experiment generate \\
  --output results/synthetic/demo_capture.npz \\
  --sources 3 --snr-db 15 --seed 42 \\
  --modulations BPSK QPSK 16QAM --csv
```

Analyze the file as an independent receiver input:

```bash
python -m rf_receiver.experiment analyze results/synthetic/demo_capture.npz \\
  --classifier constellation --output results/demo-analysis
```

The receiver's file loader supports:

- `.npz`: complex array under `iq`; `sample_rate_hz` metadata is recommended. Optional generator truth labels are deliberately not returned by `load_iq()`.
- `.npy`: one-dimensional complex samples; supply `--sample-rate-hz`.
- `.csv`: columns `i,q`; supply `--sample-rate-hz`.

For a teacher-provided CSV or NPY file:

```bash
python -m rf_receiver.experiment analyze path/to/instructor_capture.csv \\
  --sample-rate-hz 4000000 --samples-per-symbol 32 \\
  --classifier glrt --peak-threshold-db 3
```

Choose the actual sample-rate and waveform settings given by the instructor. Do not assume an absolute RF carrier from baseband samples alone. `analysis.json` and `spectrum.png` are written to the requested output directory.

## Three comparable modulation classifiers

All three methods receive the same source-separated samples in each test trial:

1. **Constellation fit:** searches phase and compares nearest-ideal-point residuals. It is an explainable baseline and is closest to a Gaussian-noise maximum-likelihood rule.
2. **Moment GLRT:** extracts normalized radial and phase moments and evaluates a diagonal Gaussian class-conditional likelihood calibrated on deterministic synthetic examples.
3. **Linear SVM:** uses the same feature family with a one-vs-rest hinge-loss linear classifier trained on a separate deterministic synthetic calibration seed family.

The GLRT/SVM calibration examples are not the independent test captures. Classifier scores are not interchangeable: lower is better for constellation/GLRT, higher margins are better for SVM.

## Reproducible experiment protocol

The no-argument experiment command runs the common protocol: 15 SNR points from -15 to +27 dB in 3 dB steps, 30 independent captures per point, source counts cycling evenly from 1 to 5, modulation combinations covering all four choices, and the three interference-band conditions. A separate calibration seed family tunes the PSD peak threshold against **mean absolute source-count error** before the test sweep. Calibration and test rows are saved separately.

```bash
python -m rf_receiver.experiment
```

That full run is intentionally larger than a quick demo. A small smoke test is:

```bash
python -m rf_receiver.experiment sweep --snr-db 0 12 24 \\
  --trials 2 --symbols 1024 --output results/smoke
```

Run one-factor-at-a-time sensitivity analysis over five parameters (SNR, number of sources, interference level, samples per symbol, and symbol count):

```bash
python -m rf_receiver.experiment sensitivity --trials 10
```

The threshold calibration, test sweep, and sensitivity tests record seeds and settings. SVM training uses a distinct fixed calibration seed family; the test sweep uses a disjoint seed range. The assignment's instructor-provided unknown files were not included in the provided folder, so they cannot be scored here; the `analyze` command is the path for those files when available.

## Outputs

The full experiment writes under `results/`:

- `threshold_calibration.csv` and `threshold_calibration_summary.csv` — candidate thresholds, selected value, and calibration objective.
- `trial_metrics.csv`, `summary.csv`, and `summary_by_source_count.csv` — raw trial and grouped results.
- `metrics.json` — settings, seeds, confidence intervals, and measurements in machine-readable form.
- `representative_iq.npz` and `representative_iq.csv` — a reproducible raw-IQ example.
- `spectrum.png`, `method_comparison.png`, and `architecture.png` — current blind scan, classifier/source-count comparison, and block diagram.
- `results/sensitivity/` — one-factor sensitivity trial rows and summaries.
- `REPORT.pdf`, `REPORT.html`, and `REPORT.md` — expanded printable report, HTML source, and concise editable technical record.

`results/constellations.png` is a historical plot from the earlier pilot-assisted baseline. It is not generated by the current blind sweep and is not current P006 evidence.

Reported metrics include exact source-count rate and absolute count error, modulation accuracy and macro-F1, carrier-offset RMSE, 3-dB bandwidth RMSE, phase-invariant symbol NMSE, and per-capture processing time. Wilson intervals are used for the source-count success rate; mean metrics have 95% confidence intervals across independent trials.

**Phase ambiguity:** without a known preamble or differential encoding, a receiver cannot know the absolute PSK/QAM constellation rotation. The hard bits are therefore emitted in the receiver's estimated canonical phase and must not be presented as absolute transmitted-bit BER. The reported NMSE is phase-invariant over the modulation's finite rotational symmetry; this removes only the unidentifiable global phase ambiguity and does not change receiver decisions.

## Code map

```text
src/rf_receiver/
  experiment.py       CLI, threshold calibration, fair sweeps, sensitivity, plots and exports
  iqio.py             NPZ/NPY/CSV input; keeps optional truth outside receiver API
  synthetic.py        1–5 source test-capture generation and evaluation-only labels
  blind_receiver.py  PSD peak scan, carrier/bandwidth fit, filtering, CFO/timing, demodulation
  classifiers.py      constellation fit, feature extraction, GLRT and linear SVM
  metrics.py          blind-evaluation metrics and uncertainty
  modulation.py       BPSK/QPSK/8-PSK/16-QAM constellations, mapper and hard demapper
  old/                retained known-preamble single-link teaching/regression baseline
    receiver.py, transmitter.py, channel.py, spectrum.py, models.py, metrics.py
tests/
  test_blind_analysis.py  file input, source-count, classifier, and independent receiver tests
  old/test_receiver.py    regression tests for the retained known-preamble baseline
matlab_simulink/
  p006_analyze_iq.m       MATLAB companion for blind IQ analysis
  p006_blind_receiver_sfun.m  Level-2 MATLAB S-function used by the model
  build_p006_simulink.m   creates the frame-based Simulink .slx model
  p006_blind_receiver.slx    generated and smoke-tested Simulink model
  test_p006_simulink.m       deterministic MATLAB/Simulink smoke test
```

The known-preamble modules remain as an educational comparison/regression baseline. They are **not** the P006 file-analysis pipeline. The MATLAB/Simulink companion follows the active blind receiver's main stages but currently implements the constellation-fit classifier only; see [`matlab_simulink/README.md`](matlab_simulink/README.md) for its assumptions and limitations.

## Known limitations to report honestly

- PSD-based peak detection needs adequate SNR and spectrally separated sources; overlapping sources may merge or cause count errors.
- The model uses rectangular pulses, a common known samples-per-symbol value, a flat channel, and at most five sources. It does not yet estimate an unknown symbol clock or model fading/multipath.
- Interference is represented by controlled band-limited noise in one of three frequency regions, in addition to AWGN; it is not a model of every real interferer.
- At low SNR, source count and modulation recognition degrade. `REPORT.md` records measured failures rather than hiding them.
- An instructor-provided unseen capture must be analyzed separately; it must not be used to tune the peak threshold or SVM.

## Tests and documentation

```bash
python -m pytest
```

- [`CODE_GUIDE.html`](CODE_GUIDE.html) — beginner-first walkthrough of the active file-based receiver, commands, assumptions, and source map.
- [`THEORY_AND_IMPLEMENTATION.md`](THEORY_AND_IMPLEMENTATION.md) — signal model and algorithm derivations.
- [`matlab_simulink/README.md`](matlab_simulink/README.md) — MATLAB and Simulink companion, build/run steps, and scope differences.
- [`ASSIGNMENT_CROSSWALK.md`](ASSIGNMENT_CROSSWALK.md) — requirement-by-requirement mapping to implementation/evidence.
- [`presentation/README.md`](presentation/README.md) — focused Python-only Slidev presentation and GitHub Pages publishing instructions.
- [`REPORT.md`](REPORT.md), [`REPORT.html`](REPORT.html), and [`REPORT.pdf`](REPORT.pdf) — measured report source and 32-page PDF. Complete the student-number field and run the instructor-selected unknown-file test before submission.
