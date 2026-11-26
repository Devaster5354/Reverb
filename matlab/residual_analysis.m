function metrics = residual_analysis(e, fs)
% RESIDUAL_ANALYSIS  Convergence curve (RMS of e in 25 ms windows) plus
% overall error statistics.

if nargin < 2, fs = 16000; end
e = e(:);
win = max(1, round(0.025 * fs));
nwin = floor(numel(e) / win);

conv = zeros(nwin, 1);
for i = 1:nwin
    seg = e((i - 1) * win + 1:i * win);
    conv(i) = sqrt(mean(seg .^ 2));
end

metrics.convergence = conv;
metrics.rms_error = sqrt(mean(e .^ 2));
metrics.max_error = max(abs(e));
end
