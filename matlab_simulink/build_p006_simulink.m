function modelFile = build_p006_simulink(iq, sampleRateHz, samplesPerSymbol, modelName)
%BUILD_P006_SIMULINK Build a runnable, frame-based P006 Simulink model.
%   FILE = BUILD_P006_SIMULINK(IQ, FS, SPS) creates p006_blind_receiver.slx
%   in this folder and places the supplied complex IQ frame in the MATLAB base
%   workspace as p006_iq_frame. The model performs offline frame analysis.
%
%   An optional MODELNAME can be supplied to create a differently named model.
%   The builder refuses to overwrite an existing model file.

if nargin < 4 || isempty(modelName)
    modelName = 'p006_blind_receiver';
end
if ~ischar(modelName) && ~isstring(modelName)
    error('p006:InvalidModelName', 'Model name must be a character vector or string.');
end
modelName = char(modelName);
if ~isvarname(modelName)
    error('p006:InvalidModelName', 'Model name must be a valid MATLAB identifier.');
end
if ~isnumeric(iq) || ~isvector(iq) || isempty(iq)
    error('p006:InvalidIQ', 'IQ input must be a non-empty numeric vector.');
end
if numel(iq) < 256
    error('p006:TooFewSamples', 'At least 256 IQ samples are required.');
end
if ~isscalar(sampleRateHz) || ~isfinite(sampleRateHz) || sampleRateHz <= 0
    error('p006:InvalidSampleRate', 'Sample rate must be positive and finite.');
end
if ~isscalar(samplesPerSymbol) || samplesPerSymbol < 4 || ...
        samplesPerSymbol ~= floor(samplesPerSymbol)
    error('p006:InvalidSPS', 'Samples per symbol must be an integer of at least 4.');
end

thisFolder = fileparts(mfilename('fullpath'));
modelFile = fullfile(thisFolder, [modelName '.slx']);
if exist(modelFile, 'file')
    error('p006:ModelExists', ...
        'Refusing to overwrite existing model: %s. Choose another model name.', modelFile);
end
if bdIsLoaded(modelName)
    error('p006:ModelAlreadyLoaded', ...
        'A model named %s is already loaded. Close it or choose another name.', modelName);
end

load_system('simulink');
addpath(thisFolder);
assignin('base', 'p006_iq_frame', double(iq(:)));

new_system(modelName);
set_param(modelName, ...
    'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '1', ...
    'StopTime', '1', ...
    'SaveOutput', 'off', ...
    'SignalLogging', 'off');
quotedFolder = strrep(thisFolder, '''', '''''');
set_param(modelName, 'InitFcn', sprintf('addpath(''%s'');', quotedFolder));

add_block('simulink/Sources/Constant', [modelName '/IQ Frame'], ...
    'Value', 'p006_iq_frame', ...
    'SampleTime', '1', ...
    'Position', [45 105 155 145]);
parameterString = sprintf('%.17g,%d,%.17g,%d', ...
    sampleRateHz, samplesPerSymbol, 3.0, numel(iq));
add_block('simulink/User-Defined Functions/Level-2 MATLAB S-Function', ...
    [modelName '/Blind P006 Receiver'], ...
    'FunctionName', 'p006_blind_receiver_sfun', ...
    'Parameters', parameterString, ...
    'Position', [235 75 435 175]);

add_line(modelName, 'IQ Frame/1', 'Blind P006 Receiver/1', 'autorouting', 'on');
outputNames = {'source_count', 'source_estimates', 'symbol_counts', ...
    'bit_counts', 'detected_bits'};
outputY = [55 110 165 220 275];
for k = 1:numel(outputNames)
    sinkPath = [modelName '/' outputNames{k}];
    add_block('simulink/Sinks/To Workspace', sinkPath, ...
        'VariableName', ['p006_' outputNames{k}], ...
        'SaveFormat', 'Array', ...
        'Position', [540 outputY(k) 665 outputY(k)+30]);
    add_line(modelName, sprintf('Blind P006 Receiver/%d', k), ...
        [outputNames{k} '/1'], 'autorouting', 'on');
end

save_system(modelName, modelFile);
end
