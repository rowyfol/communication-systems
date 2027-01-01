"""GNU Radio adapters for the P006 blind receiver.

The custom analysis remains the project implementation in ``blind_receiver``.
These blocks expose its existing scan and per-source processing stages to GRC;
they do not receive or inspect generator truth labels.
"""

from __future__ import annotations

import json
from pathlib import Path
from threading import Event, Lock

import numpy as np
import pmt
from gnuradio import gr

from .blind_receiver import analyze_iq_from_scans, scan_sources


class P006ScanBlock(gr.sync_block):
    """Pass a capture window through and publish its blind PSD source scan."""

    def __init__(
        self,
        sample_rate_hz: float = 4_000_000.0,
        samples_per_symbol: int = 32,
        capture_samples: int = 131_104,
        peak_excess_db: float = 3.0,
        max_sources: int = 5,
    ) -> None:
        self.sample_rate_hz = float(sample_rate_hz)
        self.samples_per_symbol = int(samples_per_symbol)
        self.capture_samples = int(capture_samples)
        self.peak_excess_db = float(peak_excess_db)
        self.max_sources = int(max_sources)
        if self.capture_samples < 256:
            raise ValueError("capture_samples must be at least 256")
        if not 1 <= self.max_sources <= 5:
            raise ValueError("max_sources must be between 1 and 5")

        gr.sync_block.__init__(
            self,
            name="P006: Welch PSD, source count and coarse parameter fit",
            in_sig=[(np.complex64, self.capture_samples)],
            out_sig=[(np.complex64, self.capture_samples)],
        )
        self._scan_port = pmt.intern("scan")
        self.message_port_register_out(self._scan_port)
        self._lock = Lock()
        self._scan_published = False

    def work(self, input_items, output_items):
        captures = input_items[0]
        output_items[0][:] = captures

        with self._lock:
            should_scan = not self._scan_published
            if should_scan:
                self._scan_published = True

        if should_scan and len(captures):
            scans, _, _ = scan_sources(
                captures[0],
                self.sample_rate_hz,
                self.samples_per_symbol,
                max_sources=self.max_sources,
                peak_excess_db=self.peak_excess_db,
            )
            payload = {
                "source_count": len(scans),
                "scans": [[float(center), float(width)] for center, width in scans],
                "sample_rate_hz": self.sample_rate_hz,
                "samples_per_symbol": self.samples_per_symbol,
                "peak_excess_db": self.peak_excess_db,
            }
            self.message_port_pub(self._scan_port, pmt.intern(json.dumps(payload)))

        return len(captures)


class P006RecoveryBlock(gr.sync_block):
    """Use scan metadata to run the existing CFO, timing, classifier and demod code."""

    def __init__(
        self,
        sample_rate_hz: float = 4_000_000.0,
        samples_per_symbol: int = 32,
        capture_samples: int = 131_104,
        max_symbols: int = 4_096,
        classifier: str = "constellation",
        analysis_json_path: str = "results/grc_analysis.json",
    ) -> None:
        self.sample_rate_hz = float(sample_rate_hz)
        self.samples_per_symbol = int(samples_per_symbol)
        self.capture_samples = int(capture_samples)
        self.max_symbols = int(max_symbols)
        self.classifier = str(classifier)
        self.analysis_json_path = str(analysis_json_path)
        if self.capture_samples < 256:
            raise ValueError("capture_samples must be at least 256")
        if self.max_symbols < 32:
            raise ValueError("max_symbols must be at least 32")
        if self.classifier not in ("constellation", "glrt", "svm"):
            raise ValueError("classifier must be constellation, glrt, or svm")

        gr.sync_block.__init__(
            self,
            name="P006: per-source carrier/timing fit, classifier and demodulator",
            in_sig=[(np.complex64, self.capture_samples)],
            out_sig=[(np.complex64, self.max_symbols)] * 5,
        )
        self._scan_port = pmt.intern("scan")
        self._analysis_port = pmt.intern("analysis")
        self.message_port_register_in(self._scan_port)
        self.message_port_register_out(self._analysis_port)
        self.set_msg_handler(self._scan_port, self._handle_scan)
        self._scan_ready = Event()
        self._scan_lock = Lock()
        self._scan_data: dict[str, object] | None = None
        self._cached_outputs = [np.zeros(self.max_symbols, dtype=np.complex64) for _ in range(5)]
        self._cached_message: str | None = None
        self._analysis_complete = False

    def _handle_scan(self, message) -> None:
        try:
            scan_data = json.loads(pmt.symbol_to_string(message))
            if not isinstance(scan_data, dict) or "scans" not in scan_data:
                raise ValueError("scan message must contain a scans list")
        except Exception as error:
            scan_data = {"error": str(error), "scans": []}
        with self._scan_lock:
            self._scan_data = scan_data
            self._scan_ready.set()

    def _analyze_capture(self, samples: np.ndarray) -> None:
        if not self._scan_ready.wait(timeout=30.0):
            raise RuntimeError("P006 recovery block did not receive scan metadata")
        with self._scan_lock:
            scan_data = dict(self._scan_data or {})
        if "error" in scan_data:
            raise ValueError(f"P006 scan failed: {scan_data['error']}")

        scans = [(float(pair[0]), float(pair[1])) for pair in scan_data["scans"]]
        result = analyze_iq_from_scans(
            samples,
            self.sample_rate_hz,
            self.samples_per_symbol,
            scans,
            self.classifier,
        )

        for source_index, source in enumerate(result.sources[:5]):
            symbols = np.asarray(source.corrected_symbols, dtype=np.complex64).reshape(-1)
            count = min(symbols.size, self.max_symbols)
            self._cached_outputs[source_index][:count] = symbols[:count]

        result_payload = result.to_dict()
        result_payload["scan_peak_excess_db"] = scan_data.get("peak_excess_db")
        result_payload["analysis_note"] = (
            "Receiver input was IQ plus declared sample-rate/samples-per-symbol settings; "
            "generator truth was not used. Symbol vectors are capped only for GRC display."
        )
        self._write_json(json.dumps(result_payload, indent=2))
        self._cached_message = json.dumps(
            {
                "source_count": result.source_count,
                "sample_rate_hz": result.sample_rate_hz,
                "samples_per_symbol": result.samples_per_symbol,
                "classifier": self.classifier,
                "sources": [
                    {
                        "source": index + 1,
                        "carrier_offset_hz": source.carrier_offset_hz,
                        "bandwidth_3db_hz": source.bandwidth_3db_hz,
                        "residual_cfo_hz": source.residual_cfo_hz,
                        "modulation": source.modulation,
                        "timing_offset_samples": source.timing_offset_samples,
                        "symbol_count": source.symbol_count,
                        "classifier_scores": source.classifier_scores,
                    }
                    for index, source in enumerate(result.sources)
                ],
            },
            indent=2,
        )
        self._analysis_complete = True

    def _write_json(self, payload: str) -> None:
        destination = Path(self.analysis_json_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(payload + "\n", encoding="utf-8")

    def work(self, input_items, output_items):
        captures = input_items[0]
        if not len(captures):
            return 0

        if not self._analysis_complete:
            self._analyze_capture(captures[0])
            self.message_port_pub(self._analysis_port, pmt.intern(self._cached_message))

        for source_index, output in enumerate(output_items):
            output[:] = self._cached_outputs[source_index]

        return len(captures)
