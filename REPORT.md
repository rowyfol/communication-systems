# Synthetic RF Signal Analysis and Receiver — Project Report

## Abstract

This project implements a software-only receiver for synthetic digital communication signals represented as complex in-phase/quadrature (IQ) samples. A seeded transmitter creates a known preamble and a random payload using BPSK, QPSK, 8-PSK, or 16-QAM. The channel introduces a carrier-frequency offset (CFO), a phase rotation, and additive white Gaussian noise (AWGN). The receiver performs a coarse FFT-based spectral scan, estimates CFO and phase from the known preamble, classifies the payload modulation, and demodulates the bits. Performance is measured against simulation ground truth using modulation accuracy, bit accuracy, F1, normalized mean-square error (NMSE), and CFO RMSE.

The default experiment succeeds reliably at 10 and 20 dB SNR for all four supported modulations. At 0 dB SNR, the baseline modulation classifier fails on the three PSK cases and bit recovery is poor. This is a meaningful limitation of the simple method, not a result to conceal. The project is a controlled educational simulation—not a real RF capture, hardware receiver, or universal blind signal detector.

## 1. Objective

The objective is to build and assess an end-to-end digital receiver that can infer useful properties of an observed synthetic IQ packet and recover its payload. Specifically, the experiment asks:

1. Can the receiver identify the carrier-frequency offset from a spectral scan and from a known preamble?
2. Can it distinguish the four supported modulation schemes after synchronization?
3. How accurately can it recover the payload bits as the SNR changes?
4. How do symbol error and parameter estimation change with noise?

All transmitted data and impairments are known to the experiment runner, so receiver results can be compared with exact ground truth.

## 2. Signal and channel model

A modulation mapper converts groups of payload bits into complex constellation symbols. Each symbol is repeated for eight samples to form a rectangular-pulse baseband waveform. The channel applies a frequency/phase rotation and complex Gaussian noise:

\[
 r[n] = s[n]e^{j(2\pi f_\Delta n/F_s + \phi)} + w[n],
\]

where `s[n]` is the clean transmitted IQ sample, `r[n]` is the received sample, `F_s` is the sample rate, `f_Δ` is carrier-frequency offset, `φ` is phase offset, and `w[n]` is AWGN.

The simulation uses a sample rate of 1 MHz and 8 samples per symbol, giving a symbol rate of 125 ksymbols/s. The default carrier offset is 0.017 times the symbol rate (2,125 Hz) and the fixed phase offset is 0.7 radians. The input SNR conditions are 0, 10, and 20 dB.

## 3. Receiver method

The transmitter prepends a 256-symbol known training preamble. Packet start and symbol timing are known by construction in this first version.

1. **Spectral scan:** `spectrum.py` applies a Hann window and computes a windowed FFT power spectrum. It estimates the spectrum's center of power after subtracting an out-of-band noise floor. This gives a coarse offset estimate and a spectrum plot; it is not the final carrier correction.
2. **Symbol sampling:** `receiver.integrate_symbol_samples()` averages each group of eight samples. This is appropriate to the project's rectangular pulse shape.
3. **Fine carrier synchronization:** the receiver divides the known preamble symbols out of the received preamble, unwraps the resulting phase, and fits a straight line. The fitted slope estimates CFO; the intercept estimates phase. It applies the opposite rotation to the received symbols.
4. **Modulation classification:** corrected payload symbols are compared with ideal BPSK, QPSK, 8-PSK, and 16-QAM constellations. A small complexity penalty prefers the simpler model in exact subset cases, such as QPSK versus 8-PSK.
5. **Demodulation:** each corrected sample is assigned to its nearest ideal constellation point, and that point's Gray-coded label is returned as payload bits.

This method is intentionally explainable, but has important assumptions: it knows the packet boundary and preamble, uses exact symbol timing, assumes a single flat channel, and only considers four candidate modulation types.

## 4. Experiment setup

The default command runs three deterministic trials for each of four modulation types at each of three SNR values (36 trials total):

```bash
python -m rf_receiver.experiment
```

The requested payload length is 4,096 bits. It is rounded down to a complete symbol boundary when necessary; 8-PSK uses 4,095 bits because its symbols carry three bits each. A fixed base seed and distinct per-trial seeds make results reproducible.

The experiment writes `results/trial_metrics.csv`, `results/summary.csv`, `results/metrics.json`, `results/spectrum.png`, and `results/constellations.png`.

## 5. Results

The following values are means over the three default trials. Values are rounded for readability; the generated CSV files contain full precision.

| SNR (dB) | Modulation | Modulation accuracy | Bit accuracy | Bit F1 | NMSE | CFO RMSE (Hz) |
|---:|:---|---:|---:|---:|---:|---:|
| 0 | BPSK | 0.000 | 0.4998 | 0.5044 | 0.51986 | 5.220 |
| 0 | QPSK | 0.000 | 0.4925 | 0.4667 | 0.26173 | 6.034 |
| 0 | 8-PSK | 0.000 | 0.4966 | 0.4852 | 0.16186 | 4.652 |
| 0 | 16-QAM | 1.000 | 0.9034 | 0.9029 | 0.15271 | 2.741 |
| 10 | BPSK | 1.000 | 1.0000 | 1.0000 | 0.03175 | 1.093 |
| 10 | QPSK | 1.000 | 1.0000 | 1.0000 | 0.01523 | 0.779 |
| 10 | 8-PSK | 1.000 | 1.0000 | 1.0000 | 0.01340 | 0.710 |
| 10 | 16-QAM | 1.000 | 0.9999 | 0.9999 | 0.01506 | 1.012 |
| 20 | BPSK | 1.000 | 1.0000 | 1.0000 | 0.00366 | 0.397 |
| 20 | QPSK | 1.000 | 1.0000 | 1.0000 | 0.00260 | 0.580 |
| 20 | 8-PSK | 1.000 | 1.0000 | 1.0000 | 0.00192 | 0.589 |
| 20 | 16-QAM | 1.000 | 1.0000 | 1.0000 | 0.00150 | 0.269 |

### Interpretation

- At 10 and 20 dB, the constellation points are sufficiently separated for this receiver to classify all trials correctly and recover nearly all payload bits. At 20 dB, NMSE is also lower than at 10 dB, as expected when the noise level is reduced.
- At 0 dB, the classifier chooses 16-QAM for the PSK cases. The dense candidate constellation can fit noisy points better, and this baseline does not include a statistically calibrated model-selection rule. The resulting bit accuracy is near chance for those cases. The classifier should therefore not be described as reliable at low SNR.
- The preamble-based CFO RMSE is only a few Hz or less for these trials. The separate spectral-center estimate is intentionally coarse and typically has a much larger error; see `spectral_scan_rmse_hz` in `summary.csv`. Its purpose is a broad frequency-domain scan and visualization, not replacement of the preamble estimate.
- `constellations.png` shows tight clusters at 20 dB. `spectrum.png` shows the received packet's baseband power distribution and the coarse scan estimate.

## 6. Limitations and future work

The current receiver does not model a physical RF front end, antenna, SDR, real recording, fading, multipath, multiple simultaneous transmitters, pulse shaping, automatic gain control, unknown packet detection, or blind symbol-timing recovery. Preamble and timing knowledge make the synchronization task simpler than a fully blind receiver. The classifier is nearest-constellation fitting and degrades at low SNR or for modulation types outside the candidate set.

A useful next step is to add raised-cosine pulse shaping and matched filtering, then introduce a controlled timing offset and implement timing recovery. After that, improve modulation classification using likelihood-based model selection, evaluate more SNR points and trials, and test with recorded IQ only if an authorized SDR dataset or capture is available.

## 7. Conclusion

The project demonstrates the complete path from generated bits to a noisy complex waveform and back to decoded bits. It implements both a coarse frequency-domain scan and a more precise known-preamble CFO estimator, supports four modulation formats, and evaluates performance quantitatively. The SNR sweep demonstrates where this simple receiver works and where it fails, while the documented assumptions give clear, defensible directions for future development.

## References

1. John G. Proakis and Masoud Salehi, *Digital Communications*, 5th ed., McGraw-Hill, 2008.
2. Simon Haykin, *Communication Systems*, 5th ed., Wiley, 2009.
3. The project implementation and reproducible experiment outputs in this repository: `src/rf_receiver/` and `results/`.
