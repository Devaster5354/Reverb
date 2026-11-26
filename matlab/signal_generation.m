function [x, t, components] = signal_generation(noise_type, duration, fs)
% SIGNAL_GENERATION  Synthetic noise for the digital twin (fixed seed).
%
%   tonal         240 Hz + 2nd/3rd harmonics + a little noise (fan blade-pass)
%   band          band-limited noise, 150-500 Hz
%   hvac_hum      60/120/180 Hz mains-linked hum
%   traffic       40-300 Hz rumble with slow level drift
%   machinery     two tones (motor / gear whine)
%   realistic_mix tonal + band
%
% Peak amplitude 0.4 (0.5 for the legacy types) so nothing clips.

rng(1);
n = round(duration * fs);
t = ((0:n - 1) / fs)';

switch noise_type
    case 'tonal'
        x = sin(2*pi*240*t) + 0.5*sin(2*pi*480*t) + 0.25*sin(2*pi*720*t) + 0.02*randn(n, 1);
        x = 0.4 * x / max(abs(x));
    case 'band'
        x = bandpass_noise(n, fs, 150, 500);
        x = 0.4 * x / max(abs(x));
    case 'hvac_hum'
        x = sin(2*pi*60*t) + 0.4*sin(2*pi*120*t) + 0.15*sin(2*pi*180*t) + 0.05*randn(n, 1);
        x = 0.5 * x / max(abs(x));
    case 'traffic'
        r = bandpass_noise(n, fs, 40, 300);
        drift = 0.6 + 0.4 * sin(2*pi*0.4*t);
        x = r .* drift;
        x = 0.5 * x / max(abs(x));
    case 'machinery'
        f0 = 300;
        x = sin(2*pi*f0*t) + 0.3*sin(2*pi*2*f0*t) + 0.05*randn(n, 1);
        x = 0.5 * x / max(abs(x));
    case 'realistic_mix'
        a = sin(2*pi*240*t) + 0.5*sin(2*pi*480*t) + 0.25*sin(2*pi*720*t);
        b = bandpass_noise(n, fs, 150, 500);
        x = a / max(abs(a)) + 0.6 * b / max(abs(b));
        x = 0.4 * x / max(abs(x));
    otherwise
        error('unknown noise_type "%s"', noise_type);
end

components = struct('type', noise_type);
end

function r = bandpass_noise(n, fs, lo, hi)
[b, a] = butter(4, [lo hi] / (fs / 2), 'bandpass');
r = filtfilt(b, a, randn(n, 1));
end
