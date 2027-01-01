function p006_blind_receiver_sfun(block)
%P006_BLIND_RECEIVER_SFUN Level-2 MATLAB S-function for the P006 Simulink model.
% Dialog parameters: sample rate, samples/symbol, peak threshold, frame length.
setup(block);
end

function setup(block)
block.NumDialogPrms = 4;
frameLength = block.DialogPrm(4).Data;
samplesPerSymbol = block.DialogPrm(2).Data;
if frameLength < 256 || frameLength ~= floor(frameLength)
    error('p006:InvalidFrameLength', 'Frame length must be an integer of at least 256.');
end
if samplesPerSymbol < 4 || samplesPerSymbol ~= floor(samplesPerSymbol)
    error('p006:InvalidSPS', 'Samples per symbol must be an integer of at least 4.');
end
maxBitWidth = max(1, floor(frameLength/samplesPerSymbol)*4);

block.NumInputPorts = 1;
block.NumOutputPorts = 5;
block.SetPreCompOutPortInfoToDynamic;
block.InputPort(1).Dimensions = frameLength;
block.InputPort(1).DatatypeID = 0;
block.InputPort(1).Complexity = 'Complex';
block.InputPort(1).DirectFeedthrough = true;
block.OutputPort(1).Dimensions = 1;
block.OutputPort(2).Dimensions = [5 6];
block.OutputPort(3).Dimensions = [5 1];
block.OutputPort(4).Dimensions = [5 1];
block.OutputPort(5).Dimensions = [5 maxBitWidth];
for portIndex = 1:block.NumOutputPorts
    block.OutputPort(portIndex).DatatypeID = 0;
    block.OutputPort(portIndex).Complexity = 'Real';
end
block.SampleTimes = [1 0];
block.SimStateCompliance = 'DefaultSimState';
block.RegBlockMethod('Outputs', @outputs);
end

function outputs(block)
sampleRateHz = block.DialogPrm(1).Data;
samplesPerSymbol = block.DialogPrm(2).Data;
peakExcessDb = block.DialogPrm(3).Data;
frameLength = block.DialogPrm(4).Data;
maxBitWidth = max(1, floor(frameLength/samplesPerSymbol)*4);

analysis = p006_analyze_iq( ...
    block.InputPort(1).Data, sampleRateHz, samplesPerSymbol, peakExcessDb);
estimates = zeros(5,6);
symbolCounts = zeros(5,1);
bitCounts = zeros(5,1);
detectedBits = zeros(5,maxBitWidth);
for sourceIndex = 1:min(5,analysis.sourceCount)
    source = analysis.sources(sourceIndex);
    estimates(sourceIndex,:) = [source.carrierOffsetHz, ...
        source.bandwidth3dBHz, source.residualCfoHz, source.modulationId, ...
        source.phaseRad, source.timingOffsetSamples];
    symbolCounts(sourceIndex) = source.symbolCount;
    bitCount = min(numel(source.detectedBits), maxBitWidth);
    bitCounts(sourceIndex) = bitCount;
    if bitCount > 0
        detectedBits(sourceIndex,1:bitCount) = source.detectedBits(1:bitCount);
    end
end

block.OutputPort(1).Data = analysis.sourceCount;
block.OutputPort(2).Data = estimates;
block.OutputPort(3).Data = symbolCounts;
block.OutputPort(4).Data = bitCounts;
block.OutputPort(5).Data = detectedBits;
end
