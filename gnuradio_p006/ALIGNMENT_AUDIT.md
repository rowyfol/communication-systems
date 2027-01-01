# P006 Assignment Alignment Audit

**Sources checked:** `assignment/ilovepdf_split-range/Analog_Communications_68_Projects_Final_V3-20.pdf` (P006, page 20) and `assignment/ilovepdf_split-range/Analog_Communications_68_Projects_Final_V3-1-11.pdf` (shared handbook/protocol).

## Verdict

The copied receiver is **aligned with the central P006 problem**: analyze synthetic complex-IQ files at a known sample rate while source count and modulation are unknown, estimate source/carrier/bandwidth parameters, classify/demodulate, and compare three classifiers under a reproducible experiment protocol.

It is **not possible to claim that every assignment item is fully completed** until the instructor's unknown capture is supplied and tested. The receiver also explicitly assumes rectangular pulses and a declared samples-per-symbol value; it does not estimate an arbitrary unknown symbol clock. These are documented model limits, not hidden behavior. The GRC graph preserves these assumptions and does not inject generator truth into the receiver.

## P006 project-specific requirements

| Requirement in P006 sheet | Evidence in this copy | Status and caveat |
|---|---|---|
| Receive a synthetic IQ file; sample rate is known | `src/rf_receiver/iqio.py`; `tools/npz_to_cf32.py`; `flowgraphs/p006_blind_receiver.grc` | Implemented. NPZ metadata is read by the converter. Raw GNU Radio CF32 has no embedded metadata, so the graph's sample-rate variable must match the sidecar/instructor metadata. |
| Number of sources unknown, 1–5 | `scan_sources()` and five GRC result lanes | Implemented for adequately separated spectra and adequate SNR. Overlapping sources can merge. |
| Modulation unknown among four classes | `classifiers.py` | BPSK, QPSK, 8-PSK, and 16-QAM are supported. |
| PSD/peak scan, fitting, feature extraction, GLRT/SVM, carrier estimate, demodulation | `blind_receiver.py`, `classifiers.py`, `modulation.py`; the two P006 Python blocks in GRC | Implemented. The flowgraph calls the existing routines rather than a second approximation. |
| No original labels or known preamble available to the blind receiver | GRC consumes only CF32 IQ and configured sample settings; `load_iq()` excludes truth | Implemented. Truth remains in NPZ only for independent scoring; the converter strips it before GRC. |
| 1–5 sources, four modulations, interference in three bands | `synthetic.py`, `experiment.py`, `tests/test_blind_analysis.py` | Implemented in generated tests/sweeps. The model uses controlled band-limited noise, not every real-world interferer. |
| Three methods use the same input | `experiment.run_sweep()` | Implemented for constellation fit, moment GLRT, and linear SVM. These are three classifier methods; source count, carrier, and bandwidth estimation are shared rather than independently reimplemented three times. |
| Tune a parameter with a stated objective | `tune_peak_threshold()` | Implemented: choose PSD threshold by calibration-set mean absolute source-count error, separate from test seeds. |
| Count error, F1, carrier/bandwidth RMSE, NMSE, processing time | `metrics.evaluate_blind_trial()` and copied result tables | Implemented. Macro-F1 is modulation-class F1. NMSE is phase-invariant; absolute blind bit BER is not claimed. |
| Independent instructor/unknown IQ test | `experiment analyze` accepts external files | **Outstanding:** the supplied assignment folder contains no instructor unknown-IQ file, so that particular test cannot be reported as passed. |
| Sample rate from metadata; no unsupported absolute-RF claim | `iqio.load_iq()` and receiver output | Implemented: reports baseband offsets. NPY/CSV require an explicitly supplied rate; CF32 requires the GRC sample-rate variable. |

## Shared handbook/protocol

| Common requirement | Evidence | Status and caveat |
|---|---|---|
| Executable model/block diagram | `flowgraphs/p006_blind_receiver.grc`, `results/architecture.png` | Implemented. The GRC graph is a one-capture visual model; batch measurements remain in the Python experiment runner. |
| Ideal/reference case and unit tests | `tests/test_blind_analysis.py`, `tests/old/test_receiver.py` | Implemented in this copy. Added a high-SNR/no-interference blind reference case and a noiseless known-preamble baseline case. |
| At least 15 SNR values and 30 independent trials per value | `experiment.py`, copied `REPORT.md`, `results/` | Implemented in the existing full protocol: 15 values from −15 to +27 dB and 30 trials each. The report records low-SNR failures. |
| At least five sensitivity parameters | `run_sensitivity()` | Implemented: SNR, source count, interference level, samples/symbol, and symbol count. |
| Calibration/test separation, uncertainty, fair comparisons | `experiment.py`, `metrics.py`, copied CSV/JSON | Implemented with separate seed families and confidence intervals. The independent unit is a capture, not each classifier row. |
| Complexity and software-environment discussion | `REPORT.md` | Present in the copied baseline report; regenerate the report if future algorithm changes affect measurements. |
| Code, raw data, settings, plots, README, PDF | This folder, `data/`, `results/`, `README.md`, `REPORT.pdf` | Present. The student's identifying fields and final defense still need completion. |

## Model assumptions to state during the presentation

1. The active receiver assumes rectangular symbol pulses and a configured common `samples_per_symbol` (default 32). It does not estimate an arbitrary symbol clock.
2. PSD peak counting assumes sufficiently separated sources. The current generator deliberately creates separated carriers; co-channel/overlapping sources are not solved.
3. Carrier values are offsets from complex-baseband zero, not absolute RF frequencies.
4. Without a preamble or differential coding, blind constellation rotation makes absolute bit labels ambiguous. Therefore the project reports phase-invariant symbol NMSE rather than presenting blind bits as absolute BER.
5. The GRC demo uses a fixed-size capture window to make the batch-oriented algorithm a flowgraph stage. Use the CLI for arbitrary capture sizes unless the GRC vector lengths are updated together.
6. The formal sweep/report remains a Python-run experiment to preserve the assignment's common-script reproducibility. The GRC per-capture output is supplemental, not a replacement for those results.
