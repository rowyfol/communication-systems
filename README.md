# Synthetic RF Signal Analysis and Receiver

An educational, reproducible simulation for the assignment **“Analysis and Reverse Engineering of a Synthetic RF Signal.”** It creates synthetic complex-IQ (in-phase/quadrature) data, sends it through a noisy channel with carrier-frequency and phase offsets, then estimates the carrier offset, identifies the digital modulation, recovers the payload bits, and evaluates the result against known ground truth.

> **Scope:** this is a software-only baseband simulation. It does not use an SDR, real RF hardware, or real-world recordings. The frame start and symbol timing are known by construction; the receiver estimates carrier frequency and phase from a known training preamble. This keeps the project focused on the communication-system concepts that can be measured clearly in a first implementation.
>
> **New to the code?** Open [`CODE_GUIDE.html`](CODE_GUIDE.html) in a browser for the full execution hierarchy, theory, and function-by-function walkthrough.

## What it does

- Generates seeded random payload bits and maps them to **BPSK, QPSK, 8-PSK, or 16-QAM**.
- Adds a known training preamble, rectangular pulse shaping, carrier-frequency offset, phase rotation, and complex AWGN.
- Averages each symbol interval (the matched filter for rectangular pulses).
- Performs a coarse FFT-based spectral scan, then estimates carrier offset and phase more precisely from the preamble by fitting a line to unwrapped phase error.
- Selects a modulation by comparing normalized distances to candidate constellations, then hard-decision demodulates the symbols.
- Writes per-trial and grouped metrics, a machine-readable JSON result, a spectrum plot, and a constellation plot.

## Requirements and quick start

Python 3.10 or newer is required.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
python -m rf_receiver.experiment
```

The default command tests all four modulation types at 0, 10, and 20 dB SNR, using three seeded trials at each point. Outputs are saved in `results/`:

- `trial_metrics.csv` — one row per simulated trial.
- `summary.csv` — grouped averages, fine preamble-based CFO RMSE, and coarse spectral-scan RMSE.
- `metrics.json` — the same results in JSON format.
- `constellations.png` — corrected received symbols at the highest requested SNR.
- `spectrum.png` — a windowed FFT scan of a representative received IQ packet.

A faster single-condition example:

```bash
python -m rf_receiver.experiment --snr-db 20 --trials 1 --bits 2048 --seed 42
```

The experiment runner rounds the requested payload length down to a complete symbol boundary for each modulation (for example, 2048 bits becomes 2046 for 8-PSK).

Try several SNR values, more repetitions, or a different output directory:

```bash
python -m rf_receiver.experiment --snr-db 0 5 10 15 20 --trials 10 --output results/snr-study
```

Run the tests with:

```bash
python -m pytest
```

## Project layout

```text
src/rf_receiver/
  modulation.py   constellation definitions, mapper, demapper, modulation classifier
  transmitter.py  seeded frame and rectangular-pulse generation
  channel.py      carrier offset, phase, and additive white Gaussian noise
  receiver.py     symbol integration, carrier estimation, classification, demodulation
  spectrum.py     FFT power spectrum and coarse carrier-frequency scan
  metrics.py      bit, symbol, and carrier-estimation metrics
  experiment.py   repeatable experiment runner and result/plot generation
tests/
  test_receiver.py
results/          generated results (not source code)
THEORY_AND_IMPLEMENTATION.md  beginner-friendly theory-to-code walkthrough
REPORT.md                       submission-style report with measured results
CODE_GUIDE.html                 interactive, detailed code and theory walkthrough
```

## Metrics and how to interpret them

- **Modulation accuracy:** fraction of trials where the selected modulation matches the simulated one.
- **Bit accuracy / BER:** fraction correct / fraction incorrect among payload bits. Lower BER is better.
- **Bit F1:** balances precision and recall for detecting bit value `1`; included because the assignment requests F1. For a balanced random bit stream, it should usually track bit accuracy closely.
- **NMSE:** mean squared complex-symbol error divided by transmitted-symbol power. Lower is better; zero means a perfect symbol reconstruction.
- **Symbol RMSE:** square root of mean squared complex-symbol error, in normalized constellation units.
- **Carrier-offset RMSE:** root mean square difference between the preamble-based estimate and known simulated carrier offset, in Hz.
- **Spectral-scan RMSE:** error of the coarse FFT-based spectral-center estimate relative to the simulated carrier offset, in Hz. It is a diagnostic scan, not the fine synchronization estimate.

The SNR supplied to the channel is a simulation setting, not an estimate from real-world data. The reported `estimated_snr_db` is calculated from symbol reconstruction error and is therefore an approximate, decision-directed metric.

## Limitations and next extensions

The simulation deliberately uses a rectangular pulse, exact packet boundary, exact symbol clock, a preamble known to the receiver, a flat channel, and one transmitter. The modulation classifier is a transparent nearest-constellation baseline, not a trained classifier or universal blind detector. It will become unreliable at low SNR or for signals outside the four supported choices. This baseline is useful because each limitation can be isolated and tested.

Natural next steps are pulse shaping/matched filtering with a raised-cosine filter, blind timing recovery, unknown frame detection, fading or multipath, competing transmitters, and testing with SDR-recorded IQ data. Add one extension at a time and keep the seeded tests as a regression baseline.
