# P006 — Blind Analysis of IQ Signals

Communication Systems 1 project. The program receives one IQ file with
1 to 5 mixed signals and estimates, for each signal, its carrier offset,
bandwidth, and modulation (BPSK, QPSK, 8-PSK, 16-QAM), then demodulates
the bits. It is not given the number of signals or their modulations.

## Repository map

| Folder | What is inside |
|---|---|
| `src/rf_receiver/` | Python code: generator, blind receiver, classifiers, experiments |
| `tests/` | Unit tests (`python -m pytest`) |
| `results/` | Measured experiment results (CSV/JSON, plots) |
| `presentation/` | Progress-talk slides (Slidev) + tonight walkthrough |
| `final-presentation/` | Final presentation, whole project, 28 slides (Slidev) |
| `final-report/` | Final report: LaTeX source, Makefile, figure script |
| `emergency-mode/` | Offline build kit: vendored theme, scripts, CI configs |
| `assignment/` | Assignment sheets |
| `GnuRadio/`, `matlab_simulink/` | GNU Radio / Simulink work |
| `OLD_DIR/` | Old drafts, kept for reference |

## Run

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"

# generate a test IQ file (3 signals, known answers saved for scoring)
python -m rf_receiver.experiment generate \
  --output results/synthetic/demo.npz \
  --sources 3 --snr-db 15 --seed 42 \
  --modulations BPSK QPSK 16QAM --csv

# analyze it blind
python -m rf_receiver.experiment analyze \
  results/synthetic/demo.npz \
  --classifier svm --peak-threshold-db 6 \
  --output results/demo-analysis

python -m pytest
```

## Slides and report

```bash
cd final-presentation && npm install && npm run dev   # press P for notes
cd final-report && make pdf                            # builds the report
```

No internet? See `emergency-mode/README.md`.

## Assumptions and limits

Offline complex-baseband simulation, not an SDR capture. Sample rate is
known; samples per symbol (32, so 125 ksym/s at 4 MHz) and rectangular
pulses are declared. Sources must be separated in frequency. Carrier
values are baseband offsets, not absolute RF frequencies. Absolute bit
labels are not identifiable blindly (constellation rotation), so no blind
BER is claimed.

## Results in one line

Exact source count from 6 dB SNR upward (30/30 trials); best classifier
(SVM) macro-F1 0.629 over the full -15 to +27 dB range, 1.0 at 21-24 dB.
Full protocol and numbers: `final-report/` and `results/`.
