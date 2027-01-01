%TEST_P006_SIMULINK Deterministic end-to-end MATLAB and Simulink smoke test.
% Run from MATLAB with: run('test_p006_simulink.m')
% To use a non-default model filename, set modelName before running this script.

thisFolder = fileparts(mfilename('fullpath'));
addpath(thisFolder);
if ~exist('modelName', 'var') || isempty(modelName)
    modelName = 'p006_blind_receiver';
    defaultModelFile = fullfile(thisFolder, [modelName '.slx']);
    if exist(defaultModelFile, 'file')
        suffix = char(datetime('now', 'Format', 'yyyyMMdd_HHmmss_SSS'));
        modelName = ['p006_blind_receiver_smoke_' suffix];
    end
end

rng(42, 'twister');
sampleRateHz = 4e6;
samplesPerSymbol = 32;
symbolCount = 1024;
labels = randi([0 3], symbolCount, 1);
symbols = exp(1i*(pi/4 + labels*pi/2));
baseband = repelem(symbols, samplesPerSymbol);
sampleIndex = (0:numel(baseband)-1).';
expectedOffsetHz = 300e3;
iq = baseband .* exp(1i*2*pi*expectedOffsetHz*sampleIndex/sampleRateHz + 1i*0.37) ...
    + sqrt(0.01/2)*(randn(size(baseband)) + 1i*randn(size(baseband)));

analysis = p006_analyze_iq(iq, sampleRateHz, samplesPerSymbol, 3.0);
assert(analysis.sourceCount == 1, ...
    'Expected the smoke-test capture to contain one detected source.');
assert(strcmp(analysis.sources(1).modulation, 'QPSK'), ...
    'Expected the smoke-test source to classify as QPSK.');
fprintf('MATLAB analysis passed: %s, estimated offset %.1f Hz.\n', ...
    analysis.sources(1).modulation, analysis.sources(1).carrierOffsetHz);

modelFile = build_p006_simulink(iq, sampleRateHz, samplesPerSymbol, modelName);
simOut = sim(modelName, 'ReturnWorkspaceOutputs', 'on');
countLog = simOut.get('p006_source_count');
estimateLog = simOut.get('p006_source_estimates');
assert(~isempty(countLog) && countLog(end) == 1, ...
    'Simulink did not report the expected one-source result.');
assert(~isempty(estimateLog), 'Simulink produced no source-estimate output.');
fprintf('Simulink smoke test passed. Model saved at: %s\n', modelFile);
