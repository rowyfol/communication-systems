# P006 Assignment Crosswalk

Source: `assignment/ilovepdf_split-range/Analog_Communications_68_Projects_Final_V3-20.pdf` (project P006, page 20) and the shared protocol/rubric in `assignment/ilovepdf_split-range/Analog_Communications_68_Projects_Final_V3-1-11.pdf`.

## Project-specific requirements

| Assignment requirement | Project evidence | Status / caveat |
|---|---|---|
| Program receives synthetic IQ file; sample rate is known | `iqio.load_iq()` reads NPZ/NPY/CSV; sample rate comes from NPZ metadata or explicit CLI option | Implemented. |
| Source count is unknown, from 1 to 5 | `blind_receiver.scan_sources()` estimates PSD peaks; experiment sweeps source counts 1–5 | Implemented under the stated separable-spectrum/SNR assumptions. |
| Modulation is unknown; four candidate classes | `classifiers.classify_modulation()` supports BPSK, QPSK, 8-PSK, and 16-QAM | Implemented; low-SNR errors are measured, not hidden. |
| PSD/peak count, parameter fitting, feature extraction, GLRT/SVM, carrier estimate, demodulation | `blind_receiver.py`, `classifiers.py`, and `modulation.py` | Implemented as a software baseline. PSD gives coarse center/count; a fine residual estimate follows after isolation. |
| Analyze without original transmitter labels or known preamble | `analyze_iq()` accepts only IQ, sample rate, samples-per-symbol, classifier, and detection threshold; `load_iq()` does not expose optional truth labels | Implemented. `samples_per_symbol` remains a declared waveform assumption, not a blind estimate. |
| 1–5 sources, four modulations, interference in three bands | `synthetic.generate_record()` and `experiment.run_sweep()` | Implemented in generated test data; sources are spectrally separated. The provided folder contains no hidden instructor capture to evaluate. |
| Three methods run under the same input and compare results | `run_sweep()` runs constellation fit, moment GLRT, and linear SVM on identical IQ samples per trial | Implemented. SVM/GLRT use a distinct deterministic calibration seed family. |
| Tune at least one parameter using a stated objective | `tune_peak_threshold()` searches six thresholds and minimizes mean absolute source-count error on separate calibration captures | Implemented; selected parameter and raw calibration rows are saved. |
| Final metrics: source-count error, F1, carrier/bandwidth RMSE, NMSE, processing time | `metrics.evaluate_blind_trial()` | Implemented. F1 is modulation macro-F1. NMSE is phase-invariant because blind global phase is not identifiable. Absolute bit BER is intentionally not reported. |
| Unknown/final independent test | Disjoint test seeds are used in the reproducible sweep; `analyze` accepts arbitrary external files | Software test split implemented. The instructor's actual unknown files were not supplied, so those specific captures remain untested. |

## Common experiment protocol and rubric

| Handbook item | Project implementation/evidence |
|---|---|
| Ideal/reference test and unit tests | `tests/old/test_receiver.py` verifies the noiseless known-preamble reference; `tests/test_blind_analysis.py` verifies an ideal high-SNR blind case, the scan/recovery split equivalence, file loading, source counting, classifier API, and Wilson intervals. |
| At least 15 SNR values and 30 repetitions per value | Default `python -m rf_receiver.experiment` uses -15 to +27 dB in 3 dB increments and 30 trials at every point. |
| Independent seeds and uncertainty | Calibration, SVM training, and test use distinct seed families; trial CSV stores seeds; Wilson intervals and 95% mean confidence intervals are written. |
| At least five sensitivity parameters | Sensitivity command varies SNR, source count, interference level, samples per symbol, and symbol count one at a time. |
| Fair method comparison | All three classifiers process the same capture, bandwidth, and trial settings; common data and seeds are logged. |
| Complexity and software environment | The report documents asymptotic complexity, per-trial runtime, Python/dependency versions, and linear-in-capture working memory. |
| Executable model/block diagram | `flowgraphs/p006_blind_receiver.grc` is the visual model; `results/architecture.png` and the source-level pipeline provide the algorithm view. |
| Raw data, code, plots, settings, README | `representative_iq.npz/.csv`, source code, JSON/CSV metrics, generated plots, README, and config/seed fields. |
| Scientific report PDF and defense | `REPORT.md` is the concise editable technical record; `REPORT.html` is the expanded print source and `REPORT.pdf` is a generated 32-page PDF. The student must fill in the student number, perform any instructor-selected unknown-IQ test when the file is supplied, and complete the live defense. |

## Constraints that should appear in the final defense

1. The project frequency estimates are **baseband offsets**, not absolute RF tuning frequencies.
2. Source count relies on sufficiently separated spectra. Overlapping sources are a known failure mode.
3. The synthetic pulse is rectangular and its samples-per-symbol value is explicitly configured. Estimating a fully unknown symbol clock is future work.
4. Blind constellation rotation makes absolute PSK/QAM bit labels ambiguous without training or differential coding.
5. The teacher-provided hidden captures are absent from `assignment/ilovepdf_split-range/`; no claim should be made that those particular files were passed.
6. Student number is not visible on the supplied project sheet and must be filled in before final submission.
