function [freq, mag, phase, Sxx, spectral] = fft_analysis(x, fs)
% FFT_ANALYSIS  Single-sided spectrum of x, plus the dominant frequency.

x = x(:);
n = numel(x);
X = fft(x .* hamming(n));
half = floor(n / 2);

freq = (0:half - 1)' * fs / n;
mag = abs(X(1:half)) / n;
phase = angle(X(1:half));

[Sxx, ~] = pwelch(x, hann(1024), 512, 1024, fs);

[~, i] = max(mag(2:end));
spectral.dominant_frequency = freq(i + 1);
end
