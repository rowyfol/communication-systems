import numpy as np
import pytest

from rf_receiver.blind_receiver import analyze_iq, analyze_iq_from_scans, scan_sources
from rf_receiver.classifiers import classify_modulation
from rf_receiver.iqio import load_iq, read_truth, write_iq_npz
from rf_receiver.metrics import evaluate_blind_trial, wilson_interval
from rf_receiver.synthetic import SyntheticConfig, generate_record


def test_blind_multisource_receiver_uses_iq_not_transmitter_frame():
    config = SyntheticConfig(
        source_count=3,
        snr_db=20.0,
        seed=42,
        symbol_count=4_096,
        include_interference=False,
    )
    samples, truth = generate_record(config, ["BPSK", "QPSK", "16QAM"])

    result = analyze_iq(samples, config.sample_rate_hz, config.samples_per_symbol, "constellation")
    metrics = evaluate_blind_trial(result, truth, processing_time_s=0.01)

    assert result.source_count == 3
    assert metrics["source_count_exact"] == 1.0
    assert metrics["modulation_accuracy"] == 1.0
    assert metrics["carrier_rmse_hz"] < 20.0
    assert metrics["nmse"] < 0.02


def test_split_scan_and_receiver_stages_match_single_call_api():
    config = SyntheticConfig(
        source_count=2,
        snr_db=24.0,
        seed=716,
        symbol_count=1_024,
        include_interference=False,
    )
    samples, _ = generate_record(config, ["QPSK", "16QAM"])
    scans, _, _ = scan_sources(samples, config.sample_rate_hz, config.samples_per_symbol)

    whole = analyze_iq(samples, config.sample_rate_hz, config.samples_per_symbol, "constellation")
    split = analyze_iq_from_scans(
        samples,
        config.sample_rate_hz,
        config.samples_per_symbol,
        scans,
        "constellation",
    )

    assert split.to_dict() == whole.to_dict()
    assert split.sources[0].corrected_symbols == pytest.approx(whole.sources[0].corrected_symbols)


def test_blind_receiver_ideal_no_interference_reference():
    config = SyntheticConfig(
        source_count=2,
        snr_db=240.0,
        seed=1006,
        symbol_count=2_048,
        include_interference=False,
    )
    samples, truth = generate_record(config, ["BPSK", "16QAM"])

    result = analyze_iq(samples, config.sample_rate_hz, config.samples_per_symbol, "constellation")
    metrics = evaluate_blind_trial(result, truth, processing_time_s=0.01)

    assert result.source_count == 2
    assert metrics["source_count_exact"] == 1.0
    assert metrics["modulation_accuracy"] == 1.0
    assert metrics["carrier_rmse_hz"] < 10.0


def test_qam_cfo_refinement_resolves_a_narrow_coherence_peak():
    config = SyntheticConfig(
        source_count=1,
        snr_db=30.0,
        seed=1702,
        symbol_count=2_048,
        include_interference=False,
    )
    samples, truth = generate_record(config, ["16QAM"])

    result = analyze_iq(samples, config.sample_rate_hz, config.samples_per_symbol)
    metrics = evaluate_blind_trial(result, truth, processing_time_s=0.01)

    assert result.sources[0].modulation == "16QAM"
    assert metrics["carrier_rmse_hz"] < 2.0
    assert metrics["nmse"] < 0.002


def test_spectral_peak_count_supports_one_to_five_sources():
    for source_count in range(1, 6):
        config = SyntheticConfig(
            source_count=source_count,
            snr_db=25.0,
            seed=600 + source_count,
            symbol_count=2_048,
            include_interference=False,
        )
        samples, _ = generate_record(config)
        estimates, _, _ = scan_sources(samples, config.sample_rate_hz, config.samples_per_symbol)
        assert len(estimates) == source_count


def test_all_three_modulation_classifier_methods_return_supported_label():
    config = SyntheticConfig(
        source_count=1,
        snr_db=20.0,
        seed=71,
        symbol_count=2_048,
        include_interference=False,
    )
    samples, _ = generate_record(config, ["QPSK"])
    result = analyze_iq(samples, config.sample_rate_hz, config.samples_per_symbol, "constellation")
    symbol_samples = result.sources[0].corrected_symbols

    for method in ("constellation", "glrt", "svm"):
        label, scores = classify_modulation(symbol_samples, method)
        assert label in ("BPSK", "QPSK", "8PSK", "16QAM")
        assert set(scores) == {"BPSK", "QPSK", "8PSK", "16QAM"}


def test_npz_iq_loader_keeps_truth_out_of_receiver_record(tmp_path):
    samples = np.asarray([1 + 2j, 3 - 4j] * 200, dtype=np.complex64)
    path = tmp_path / "capture.npz"
    truth = {"source_count": 1, "sources": []}
    write_iq_npz(path, samples, 4_000_000.0, truth)

    loaded = load_iq(path)

    assert np.array_equal(loaded.samples, samples)
    assert loaded.sample_rate_hz == 4_000_000.0
    assert not hasattr(loaded, "truth")
    assert read_truth(path) == truth


def test_non_metadata_iq_file_requires_sample_rate(tmp_path):
    path = tmp_path / "capture.npy"
    np.save(path, np.ones(512, dtype=np.complex64))

    with pytest.raises(ValueError, match="sample rate is missing"):
        load_iq(path)


def test_wilson_interval_is_bounded_and_contains_sample_rate():
    low, high = wilson_interval(successes=27, trials=30)
    assert 0.0 <= low < 0.9 < high <= 1.0
