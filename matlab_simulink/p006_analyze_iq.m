function result = p006_analyze_iq(iq, sampleRateHz, samplesPerSymbol, peakExcessDb)
%P006_ANALYZE_IQ Blind analysis of a complex IQ capture for the P006 project.
%   RESULT = P006_ANALYZE_IQ(IQ, FS, SPS, PEAKEXCESSDB) estimates up to five
%   spectrally separated sources, refines their carrier/timing, classifies
%   BPSK/QPSK/8-PSK/16-QAM by constellation fit, and emits hard bits.
%
%   This is an offline MATLAB companion to src/rf_receiver/blind_receiver.py.
%   It assumes rectangular pulses, known samples-per-symbol, and frequency-
%   separable sources, as does the Python project. Absolute RF frequency and
%   absolute PSK/QAM bit labels are not identifiable without extra metadata.

if nargin < 4 || isempty(peakExcessDb)
    peakExcessDb = 3.0;
end
if ~isnumeric(iq) || ~isvector(iq) || isempty(iq)
    error('p006:InvalidIQ', 'IQ input must be a non-empty numeric vector.');
end
if ~isscalar(sampleRateHz) || ~isfinite(sampleRateHz) || sampleRateHz <= 0
    error('p006:InvalidSampleRate', 'Sample rate must be a positive finite scalar.');
end
if ~isscalar(samplesPerSymbol) || samplesPerSymbol < 4 || ...
        samplesPerSymbol ~= floor(samplesPerSymbol)
    error('p006:InvalidSPS', 'Samples per symbol must be an integer of at least 4.');
end
if ~isscalar(peakExcessDb) || ~isfinite(peakExcessDb) || peakExcessDb < 0
    error('p006:InvalidThreshold', 'Peak excess threshold must be non-negative.');
end

values = double(iq(:));
if any(~isfinite(real(values))) || any(~isfinite(imag(values)))
    error('p006:NonFiniteIQ', 'IQ input contains NaN or infinite values.');
end

[scans, scanFrequenciesHz, scanPsdDb] = scan_sources( ...
    values, sampleRateHz, samplesPerSymbol, peakExcessDb);
symbolRateHz = sampleRateHz / samplesPerSymbol;
sampleIndex = (0:numel(values)-1).';
emptySource = struct( ...
    'carrierOffsetHz', 0, 'bandwidth3dBHz', 0, 'residualCfoHz', 0, ...
    'modulation', '', 'modulationId', 0, 'phaseRad', 0, ...
    'timingOffsetSamples', 0, 'symbolCount', 0, 'detectedBits', [], ...
    'correctedSymbols', []);
sources = repmat(emptySource, size(scans, 1), 1);

for sourceIndex = 1:size(scans, 1)
    coarseCarrierHz = scans(sourceIndex, 1);
    bandwidthHz = scans(sourceIndex, 2);
    filtered = bandpass_one_source(values, sampleRateHz, coarseCarrierHz, symbolRateHz);
    timingOffset = estimate_timing_offset(filtered, samplesPerSymbol);
    sampleCfoHz = estimate_sample_cfo( ...
        filtered, sampleRateHz, samplesPerSymbol, timingOffset);
    sampleCorrected = filtered .* exp(-2i*pi*sampleCfoHz*sampleIndex/sampleRateHz);
    initialSymbols = symbol_average(sampleCorrected, timingOffset, samplesPerSymbol);
    initialModulation = classify_constellation(initialSymbols);
    symbolCfoHz = estimate_symbol_cfo( ...
        initialSymbols, symbolRateHz, initialModulation);
    residualCfoHz = sampleCfoHz + symbolCfoHz;
    corrected = filtered .* exp(-2i*pi*residualCfoHz*sampleIndex/sampleRateHz);
    symbolValues = symbol_average(corrected, timingOffset, samplesPerSymbol);
    modulation = classify_constellation(symbolValues);
    [aligned, phaseRad] = align_constellation(symbolValues, modulation);
    detectedBits = demap_constellation(aligned, modulation);

    sources(sourceIndex).carrierOffsetHz = coarseCarrierHz + residualCfoHz;
    sources(sourceIndex).bandwidth3dBHz = bandwidthHz;
    sources(sourceIndex).residualCfoHz = residualCfoHz;
    sources(sourceIndex).modulation = modulation;
    sources(sourceIndex).modulationId = modulation_id(modulation);
    sources(sourceIndex).phaseRad = phaseRad;
    sources(sourceIndex).timingOffsetSamples = timingOffset;
    sources(sourceIndex).symbolCount = numel(symbolValues);
    sources(sourceIndex).detectedBits = detectedBits;
    sources(sourceIndex).correctedSymbols = aligned;
end

result = struct();
result.sourceCount = numel(sources);
result.sampleRateHz = sampleRateHz;
result.samplesPerSymbol = samplesPerSymbol;
result.sources = sources;
result.scanFrequenciesHz = scanFrequenciesHz;
result.scanPsdDb = scanPsdDb;
result.classifier = 'constellation';
end

function [frequencies, psd] = estimate_power_spectrum(values, sampleRateHz)
if numel(values) < 256
    error('p006:TooFewSamples', 'At least 256 IQ samples are required for a PSD estimate.');
end
segmentLength = min(8192, numel(values));
if segmentLength < 128
    error('p006:ShortPSD', 'PSD segment length must be at least 128 samples.');
end
step = max(1, floor(segmentLength/2));
fftSize = 2^nextpow2(segmentLength*2);
window = 0.5 - 0.5*cos(2*pi*(0:segmentLength-1)'/(segmentLength-1));
normalization = sampleRateHz * max(sum(window.^2), eps);
accumulated = zeros(fftSize, 1);
segmentCount = 0;
for first = 1:step:(numel(values)-segmentLength+1)
    block = values(first:first+segmentLength-1) .* window;
    spectrum = fftshift(fft(block, fftSize));
    accumulated = accumulated + abs(spectrum).^2 / normalization;
    segmentCount = segmentCount + 1;
end
if segmentCount == 0
    error('p006:NoPSDFrames', 'Not enough IQ samples to form a PSD segment.');
end
psd = accumulated / segmentCount;
frequencies = (-floor(fftSize/2):ceil(fftSize/2)-1).' * (sampleRateHz/fftSize);
end

function [estimates, frequencies, psdDb] = scan_sources(values, sampleRateHz, samplesPerSymbol, peakExcessDb)
[frequencies, psd] = estimate_power_spectrum(values, sampleRateHz);
binSpacing = frequencies(2) - frequencies(1);
symbolRateHz = sampleRateHz / samplesPerSymbol;
smoothingBins = max(9, round(0.12*symbolRateHz/binSpacing));
smoothingBins = min(smoothingBins, numel(psd));
smooth = conv(psd, ones(smoothingBins,1)/smoothingBins, 'same');
integrationBins = max(3, round(2.0*symbolRateHz/binSpacing));
integrationBins = min(integrationBins, numel(psd));
integrated = conv(smooth, ones(integrationBins,1), 'same');
logIntegrated = 10*log10(max(integrated, realmin));
baselineDb = percentile_linear(logIntegrated, 35);
if numel(logIntegrated) < 3
    peakIndices = zeros(0,1);
else
    peakIndices = find(logIntegrated(2:end-1) >= logIntegrated(1:end-2) & ...
        logIntegrated(2:end-1) > logIntegrated(3:end)) + 1;
end
peakIndices = peakIndices(logIntegrated(peakIndices) >= baselineDb + peakExcessDb);
if ~isempty(peakIndices)
    strongestDb = max(logIntegrated(peakIndices));
    peakIndices = peakIndices(logIntegrated(peakIndices) >= strongestDb - 15);
end
psdDb = 10*log10(max(psd, realmin));
if isempty(peakIndices)
    estimates = zeros(0,2);
    return;
end

minimumSeparationHz = max(3*symbolRateHz, 0.012*sampleRateHz);
[~, order] = sort(logIntegrated(peakIndices), 'descend');
ranked = peakIndices(order);
selected = zeros(0,1);
for candidate = ranked(:).'
    if isempty(selected) || all(abs(frequencies(candidate)-frequencies(selected)) >= minimumSeparationHz)
        selected(end+1,1) = candidate; %#ok<AGROW>
    end
    if numel(selected) >= 5
        break;
    end
end

halfWindow = max(3, ceil(0.85*symbolRateHz/binSpacing));
floorPower = percentile_linear(psd, 25);
estimates = zeros(numel(selected),2);
for k = 1:numel(selected)
    index = selected(k);
    left = max(1, index-halfWindow);
    right = min(numel(psd), index+halfWindow);
    localPower = max(smooth(left:right)-floorPower, 0);
    totalPower = sum(localPower);
    centerHz = frequencies(index);
    if totalPower > eps
        centerHz = sum(frequencies(left:right).*localPower) / totalPower;
    end
    halfPower = smooth(index) / (10^(3/10));
    leftEdge = index;
    rightEdge = index;
    while leftEdge > 1 && smooth(leftEdge-1) >= halfPower && index-leftEdge < halfWindow
        leftEdge = leftEdge - 1;
    end
    while rightEdge < numel(smooth) && smooth(rightEdge+1) >= halfPower && rightEdge-index < halfWindow
        rightEdge = rightEdge + 1;
    end
    widthHz = max(binSpacing, frequencies(rightEdge)-frequencies(leftEdge)+binSpacing);
    estimates(k,:) = [centerHz, widthHz];
end
estimates = sortrows(estimates, 1);
end

function value = percentile_linear(values, percent)
ordered = sort(values(:));
if isempty(ordered)
    value = NaN;
    return;
end
position = 1 + (numel(ordered)-1)*(percent/100);
lo = floor(position);
hi = ceil(position);
if lo == hi
    value = ordered(lo);
else
    value = ordered(lo) + (position-lo)*(ordered(hi)-ordered(lo));
end
end

function filtered = bandpass_one_source(values, sampleRateHz, centerHz, symbolRateHz)
count = numel(values);
sampleIndex = (0:count-1).';
downconverted = values .* exp(-2i*pi*centerHz*sampleIndex/sampleRateHz);
if mod(count,2) == 0
    frequencies = [0:count/2-1, -count/2:-1].' * (sampleRateHz/count);
else
    frequencies = [0:(count-1)/2, -(count-1)/2:-1].' * (sampleRateHz/count);
end
cutoff = min(2.60*symbolRateHz, 0.45*sampleRateHz);
transition = max(sampleRateHz/count*4, 0.25*symbolRateHz);
distance = abs(frequencies);
mask = ones(count,1);
mask(distance >= cutoff+transition) = 0;
taper = distance > cutoff & distance < cutoff+transition;
mask(taper) = 0.5*(1+cos(pi*(distance(taper)-cutoff)/transition));
filtered = ifft(fft(downconverted).*mask);
end

function timingOffset = estimate_timing_offset(values, samplesPerSymbol)
differences = abs(diff(values)).^2;
phase = mod((1:numel(values)-1).', samplesPerSymbol);
energy = accumarray(phase+1, differences, [samplesPerSymbol,1], @sum, 0);
[~, index] = max(energy);
timingOffset = index-1;
end

function frequencyHz = estimate_sample_cfo(values, sampleRateHz, samplesPerSymbol, timingOffset)
count = numel(values);
lag = max(1, floor(samplesPerSymbol/4));
if count <= lag
    frequencyHz = 0;
    return;
end
indices = (lag:count-1).';
phaseInSymbol = mod(indices-timingOffset, samplesPerSymbol);
guard = max(1, floor(samplesPerSymbol/4));
valid = phaseInSymbol >= guard & phaseInSymbol+lag <= samplesPerSymbol-guard;
if ~any(valid)
    valid = phaseInSymbol+lag < samplesPerSymbol;
end
selected = indices(valid);
correlation = sum(values(selected+1).*conj(values(selected-lag+1)));
if abs(correlation) <= eps
    frequencyHz = 0;
else
    frequencyHz = angle(correlation)*sampleRateHz/(2*pi*lag);
end
end

function symbols = symbol_average(values, startOffset, samplesPerSymbol)
usable = floor((numel(values)-startOffset)/samplesPerSymbol);
if usable < 32
    error('p006:TooFewSymbols', 'Not enough complete symbols after timing alignment.');
end
first = startOffset+1;
last = first+usable*samplesPerSymbol-1;
blocks = reshape(values(first:last), samplesPerSymbol, usable);
symbols = mean(blocks, 1).';
edge = min(8, max(0, floor(numel(symbols)/20)));
if edge > 0
    symbols = symbols(edge+1:end-edge);
end
end

function frequencyHz = estimate_symbol_cfo(symbols, symbolRateHz, modulation)
values = symbols(:);
if numel(values) < 64
    frequencyHz = 0;
    return;
end
order = moment_order(modulation);
powered = values.^order;
normalization = mean(abs(values).^order);
if normalization <= eps
    frequencyHz = 0;
    return;
end
fftSize = 2^nextpow2(numel(values)*16);
window = 0.5-0.5*cos(2*pi*(0:numel(values)-1)'/(numel(values)-1));
spectrum = abs(fftshift(fft(powered.*window, fftSize)));
frequenciesHz = (-floor(fftSize/2):ceil(fftSize/2)-1).' * ...
    (symbolRateHz/(fftSize*order));
searchLimitHz = min(6000, 0.49*symbolRateHz/order);
searchable = find(abs(frequenciesHz) <= searchLimitHz);
if isempty(searchable)
    frequencyHz = 0;
    return;
end
[~, localIndex] = max(spectrum(searchable));
bestOffsetHz = frequenciesHz(searchable(localIndex));
frequencyStepHz = symbolRateHz/(fftSize*order);
candidates = bestOffsetHz + linspace(-2,2,21)*frequencyStepHz;
indices = (0:numel(values)-1).';
scores = zeros(size(candidates));
for k = 1:numel(candidates)
    phase = 2*pi*order/symbolRateHz*candidates(k)*indices;
    correctedMoment = sum(exp(-1i*phase).*powered);
    scores(k) = abs(correctedMoment)/(numel(values)*normalization);
end
[bestScore, bestIndex] = max(scores);
if bestScore > 0.03
    frequencyHz = candidates(bestIndex);
else
    frequencyHz = 0;
end
end

function modulation = classify_constellation(symbols)
values = symbols(:);
if numel(values) < 32
    error('p006:TooFewSymbolsForClassification', ...
        'At least 32 symbols are required for constellation classification.');
end
power = mean(abs(values).^2);
if power <= eps
    error('p006:ZeroPower', 'Cannot classify a zero-power symbol sequence.');
end
normalized = values/sqrt(power);
modulations = {'BPSK','QPSK','8PSK','16QAM'};
periods = [pi, pi/2, pi/4, pi/2];
scores = zeros(1,numel(modulations));
for m = 1:numel(modulations)
    points = constellation_points(modulations{m});
    period = periods(m);
    bestPhase = 0;
    bestError = inf;
    for phase = (0:31)*(period/32)
        errorValue = nearest_constellation_error(normalized.*exp(-1i*phase), points);
        if errorValue < bestError
            bestError = errorValue;
            bestPhase = phase;
        end
    end
    step = period/32;
    for refinement = 1:4
        step = step/2;
        for shift = -2:2
            phase = mod(bestPhase+shift*step, period);
            errorValue = nearest_constellation_error(normalized.*exp(-1i*phase), points);
            if errorValue < bestError
                bestError = errorValue;
                bestPhase = phase;
            end
        end
    end
    scores(m) = bestError + 0.01*log2(numel(points));
end
[~, selected] = min(scores);
modulation = modulations{selected};
end

function [aligned, phaseRad] = align_constellation(symbols, modulation)
values = symbols(:);
power = mean(abs(values).^2);
if power <= eps
    error('p006:ZeroPower', 'Cannot phase-align a zero-power signal.');
end
normalized = values/sqrt(power);
points = constellation_points(modulation);
period = phase_period(modulation);
bestPhase = 0;
bestError = inf;
for phase = (0:63)*(period/64)
    errorValue = nearest_constellation_error(normalized.*exp(-1i*phase), points);
    if errorValue < bestError
        bestError = errorValue;
        bestPhase = phase;
    end
end
step = period/64;
for refinement = 1:5
    step = step/2;
    for shift = -2:2
        phase = mod(bestPhase+shift*step, period);
        errorValue = nearest_constellation_error(normalized.*exp(-1i*phase), points);
        if errorValue < bestError
            bestError = errorValue;
            bestPhase = phase;
        end
    end
end
phaseRad = bestPhase;
aligned = normalized.*exp(-1i*bestPhase);
end

function errorValue = nearest_constellation_error(values, points)
distances = abs(values(:)-reshape(points,1,[])).^2;
errorValue = mean(min(distances,[],2));
end

function bits = demap_constellation(symbols, modulation)
points = constellation_points(modulation);
labels = (0:numel(points)-1).';
received = symbols(:);
distances = abs(received-reshape(points,1,[])).^2;
[~, nearest] = min(distances,[],2);
width = log2(numel(points));
bitLabels = zeros(numel(labels),width);
for bitIndex = 1:width
    bitLabels(:,bitIndex) = bitget(uint32(labels), width-bitIndex+1);
end
bits = reshape(bitLabels(nearest,:).',[],1);
end

function points = constellation_points(modulation)
switch modulation
    case 'BPSK'
        points = [1; -1];
    case 'QPSK'
        phasesByLabel = [pi/4; 3*pi/4; 7*pi/4; 5*pi/4];
        points = exp(1i*phasesByLabel);
    case '8PSK'
        grayToBinary = [0; 1; 3; 2; 7; 6; 4; 5];
        points = exp(2i*pi*grayToBinary/8);
    case '16QAM'
        grayLevel = [-3; -1; 3; 1];
        points = zeros(16,1);
        for label = 0:15
            inPhasePair = floor(label/4)+1;
            quadraturePair = mod(label,4)+1;
            points(label+1) = (grayLevel(inPhasePair) + ...
                1i*grayLevel(quadraturePair))/sqrt(10);
        end
    otherwise
        error('p006:UnsupportedModulation', 'Unsupported modulation: %s', modulation);
end
end

function period = phase_period(modulation)
switch modulation
    case 'BPSK'
        period = pi;
    case {'QPSK','16QAM'}
        period = pi/2;
    case '8PSK'
        period = pi/4;
    otherwise
        error('p006:UnsupportedModulation', 'Unsupported modulation: %s', modulation);
end
end

function order = moment_order(modulation)
switch modulation
    case 'BPSK'
        order = 2;
    case 'QPSK'
        order = 4;
    case '8PSK'
        order = 8;
    case '16QAM'
        order = 4;
    otherwise
        error('p006:UnsupportedModulation', 'Unsupported modulation: %s', modulation);
end
end

function id = modulation_id(modulation)
switch modulation
    case 'BPSK'
        id = 1;
    case 'QPSK'
        id = 2;
    case '8PSK'
        id = 3;
    case '16QAM'
        id = 4;
    otherwise
        id = 0;
end
end
