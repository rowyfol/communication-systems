# Tonight walkthrough — running the program live

Goal: show, in order, the things the slides talk about. Each step says
what to run, what you will see, and one sentence you can say.
Run everything from the repository root.

## 0. Setup (once)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
```

Say: "The project is a Python package; this installs it with its tests."

## 1. Generate an IQ file (slides: synthetic.py, saving the file)

```bash
python -m rf_receiver.experiment generate \
  --output results/synthetic/demo.npz \
  --sources 3 --snr-db 15 --seed 42 \
  --modulations BPSK QPSK 16QAM --csv
```

You get `demo.npz` (IQ samples + sample rate + truth for scoring)
and `demo.csv` (plain i,q columns you can open anywhere).

Say: "Three signals, BPSK, QPSK and 16-QAM, SNR 15 dB. Seed 42 means
anyone running this gets exactly the same file."

Change one thing and re-run to show control, for example `--snr-db -9`
(noise much stronger) or `--sources 1`. Same command, new file.

## 2. Look inside the file (slides: known vs unknown)

```bash
python - <<'PY'
import numpy as np
d = np.load("results/synthetic/demo.npz")
print(d.files)                 # what is stored
iq = d["iq"]
print(iq.shape, iq.dtype)      # how many complex samples
print(iq[:5])                  # first samples: I + jQ
PY
```

Say: "This is all the receiver gets: complex samples. No labels."

## 3. See the signals in frequency (slides: carrier shift, anchors)

```bash
python - <<'PY'
import numpy as np, matplotlib.pyplot as plt
d = np.load("results/synthetic/demo.npz"); iq = d["iq"]; Fs = 4_000_000
spec = np.fft.fftshift(np.fft.fft(iq * np.hanning(iq.size)))
f = np.fft.fftshift(np.fft.fftfreq(iq.size, 1/Fs)) / 1e6
plt.plot(f, 20*np.log10(np.abs(spec)+1e-9)); plt.xlabel("MHz"); plt.show()
PY
```

You should see three bumps at three different frequencies.

Say: "Each bump is one signal. The carrier shift in synthetic.py is
what put them at different places; without it they would all sit at 0."

## 4. Run the receiver on it (slides: what the program must estimate)

```bash
python -m rf_receiver.experiment analyze \
  results/synthetic/demo.npz \
  --classifier svm --peak-threshold-db 6 \
  --output results/demo-analysis
```

Say: "The receiver was not told there are three signals or their
modulations. It estimates count, carrier, bandwidth and modulation."

Note: pass `--peak-threshold-db 6` (the calibrated value). The CLI
default is still 3; fixing that default is on my next-steps list.

## 5. Show it is tested (slides: where I am now)

```bash
python -m pytest -q
```

Say: "Unit tests check the generator and receiver pieces separately."

## 6. If asked about experiments (do NOT run live, it is slow)

The full sweep is 15 SNR values x 30 trials = 450 captures:

```bash
python -m rf_receiver.experiment sweep --output results
```

Show the saved results instead of running this in the meeting.

## If something fails

- `ModuleNotFoundError: rf_receiver` -> venv not active, redo step 0.
- No plot window -> save instead: replace `plt.show()` with
  `plt.savefig("spectrum.png")` and open the image.
- Receiver finds wrong count at low SNR -> that is expected; use
  `--snr-db 15` for the demo and mention the sweep shows the failure.
