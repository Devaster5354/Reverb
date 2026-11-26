function reverb_graph_builder(export_dir)
% REVERB_GRAPH_BUILDER  Report figures from exports/mat/telemetry.mat.
% (This file went missing in the "Reverb Rebuilt" reorganisation, so the
% original run_all.m crashed at its last line; restored and rewritten.)

if nargin < 1
    export_dir = fullfile(fileparts(mfilename('fullpath')), '..', 'exports', 'mat');
end
plots_dir = fullfile(export_dir, '..', 'plots');
if ~exist(plots_dir, 'dir'), mkdir(plots_dir); end

path = fullfile(export_dir, 'telemetry.mat');
if ~exist(path, 'file')
    warning('reverb_graph_builder: %s not found, skipping figures.', path);
    return;
end
data = load(path);
fs = data.fs;

n_show = min(numel(data.t), fs * 3);
fig = figure('Visible', 'off');
plot(data.t(1:n_show), data.x(1:n_show), 'DisplayName', 'Reference noise'); hold on;
plot(data.t(1:n_show), data.d(1:n_show), 'DisplayName', 'Primary at error mic');
plot(data.t(1:n_show), data.e(1:n_show), 'DisplayName', 'Residual');
title('ANC time-domain suppression (first 3 s)'); xlabel('Time (s)'); ylabel('Amplitude');
legend; grid on;
saveas(fig, fullfile(plots_dir, 'waveform_comparison.png')); close(fig);

fig = figure('Visible', 'off');
spectrogram(data.x, 256, 128, 512, fs, 'yaxis');
title('Reference noise spectrogram');
saveas(fig, fullfile(plots_dir, 'spectrogram.png')); close(fig);

fig = figure('Visible', 'off');
plot(data.freq, data.mag); xlim([0 1500]);
title('Reference spectrum'); xlabel('Frequency (Hz)'); ylabel('Magnitude'); grid on;
saveas(fig, fullfile(plots_dir, 'fft_before.png')); close(fig);

n = numel(data.e);
E = abs(fft(data.e .* hamming(n))) / n;
f = (0:floor(n / 2) - 1)' * fs / n;
fig = figure('Visible', 'off');
plot(f, E(1:floor(n / 2))); xlim([0 1500]);
title('Residual spectrum'); xlabel('Frequency (Hz)'); ylabel('Magnitude'); grid on;
saveas(fig, fullfile(plots_dir, 'fft_after.png')); close(fig);

fig = figure('Visible', 'off');
plot((0:numel(data.convergence) - 1) * 0.025, data.convergence, 'LineWidth', 2);
title('Convergence: residual RMS per 25 ms'); xlabel('Time (s)'); ylabel('RMS'); grid on;
saveas(fig, fullfile(plots_dir, 'convergence_curve.png')); close(fig);

fig = figure('Visible', 'off');
bar(categorical({'Before ANC', 'After ANC'}), [data.rms_before, data.rms_after]);
ylabel('RMS'); title(sprintf('RMS after settling: %.1f dB attenuation', data.attenuation_db)); grid on;
saveas(fig, fullfile(plots_dir, 'rms_comparison.png')); close(fig);

fprintf('figures written to %s\n', plots_dir);
end
