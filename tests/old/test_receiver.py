import numpy as np
import pytest

from rf_receiver.old.channel import pass_through_channel
from rf_receiver.old.metrics import evaluate
from rf_receiver.old.models import SimulationConfig
from rf_receiver.modulation import SUPPORTED_MODULATIONS, bits_per_symbol, demap_symbols, map_bits
from rf_receiver.old.receiver import estimate_carrier_offset, receive
from rf_receiver.old.spectrum import coarse_frequency_estimate
from rf_receiver.old.transmitter import create_frame


@pytest.mark.parametrize("modulation", SUPPORTED_MODULATIONS)
def test_mapper_and_demapper_are_exact_without_noise(modulation):
    width = bits_per_symbol(modulation)
    bits = np.random.default_rng(31).integers(0, 2, size=128 * width, dtype=np.uint8)
    assert np.array_equal(demap_symbols(map_bits(bits, modulation), modulation), bits)


def test_spectral_scan_finds_a_coarse_frequency_offset():
    sample_rate = 1_000_000.0
    expected_offset = 2_500.0
    samples_per_symbol = 8
    symbol_index = np.arange(32_768 // samples_per_symbol)
    sample_index = np.arange(symbol_index.size * samples_per_symbol)
    rng = np.random.default_rng(13)
    symbols = rng.choice(np.array([-1.0, 1.0]), size=symbol_index.size)
    waveform = np.repeat(symbols, samples_per_symbol)
    received = waveform * np.exp(2j * np.pi * expected_offset * sample_index / sample_rate)

    estimate = coarse_frequency_estimate(received, sample_rate, 10_000.0, 125_000.0)

    assert abs(estimate - expected_offset) < 100.0


def test_carrier_offset_estimator_recovers_linear_phase_slope():
    symbol_rate = 100_000.0
    expected_offset = -1_250.0
    known = np.ones(32, dtype=np.complex128)
    index = np.arange(known.size)
    phase = 0.42 + 2.0 * np.pi * expected_offset * index / symbol_rate
    received = known * np.exp(1j * phase)

    estimated_offset, estimated_phase, _ = estimate_carrier_offset(received, known, symbol_rate)

    assert estimated_offset == pytest.approx(expected_offset, abs=1e-8)
    assert estimated_phase == pytest.approx(0.42, abs=1e-8)


@pytest.mark.parametrize("modulation", SUPPORTED_MODULATIONS)
def test_end_to_end_receiver_at_high_snr(modulation):
    config = SimulationConfig(
        modulation=modulation,
        snr_db=25.0,
        carrier_offset_hz=1_700.0,
        payload_bit_count=4_092,
        seed=101,
    )
    frame = create_frame(config)
    channel = pass_through_channel(frame.frame_symbols, config)

    output = receive(channel.received_samples, frame, config)
    metrics = evaluate(output, frame, config)

    assert output.estimated_modulation == modulation
    assert metrics["bit_accuracy"] > 0.99
    assert metrics["carrier_offset_abs_error_hz"] < 30.0
    assert metrics["nmse"] < 0.02
