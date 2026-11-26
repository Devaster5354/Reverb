function results = anc_core_simulation(params)
% ANC_CORE_SIMULATION  Closed-loop Filtered-x LMS simulation of the duct.
%
% Line-for-line mirror of anc_core/pipeline.py (AncPipeline with the
% predictor bypassed and the divergence guard off) and
% firmware/src/anc_controller.cpp:
%
%   y(k)    = -w' * x_window(k)            controller output (newest sample first)
%   y_d(k)  = y(k - Lc)                    loop latency (firmware + I/O)
%   e(k)    = d(k) + S_true * y_d(k)       what the error mic hears
%   xf(k)   = S_hat * x(k)                 filtered reference (S_hat includes latency)
%   w       = (1-leak) w + mu/(|xf|^2+eps) * e(k) * xf_window(k)
%
% d(k) = x(k - Dp): the primary path is a pure delay of
% (ref_to_speaker + speaker_to_error)/c.

fs = params.fs;
L = params.L;
mu = params.mu;
leak = params.leakage;
nlms_eps = params.eps;

[x, t] = signal_generation(params.noise_type, params.duration, fs);
x = x(:);
t = t(:);
n = numel(x);

Dp = round((params.ref_to_speaker_m + params.speaker_to_error_m) / params.speed_of_sound * fs);
Lc = round(params.loop_latency_ms / 1000 * fs);

S_true = secondary_path_duct_model(fs, params.speaker_to_error_m, params.speed_of_sound, 0.3);
S_hat = [zeros(1, Lc), S_true];
if numel(S_hat) > params.secondary_path_taps
    error('secondary path needs %d taps but secondary_path_taps = %d', ...
        numel(S_hat), params.secondary_path_taps);
end
S_hat = [S_hat, zeros(1, params.secondary_path_taps - numel(S_hat))];

d = [zeros(Dp, 1); x(1:n - Dp)];

Ls = numel(S_hat);
Lp = numel(S_true);
Lx = max(L, Ls);

xpad = [zeros(Lx - 1, 1); x];            % x with history padding
xfpad = zeros(L - 1 + n, 1);             % filtered reference with padding
ydpad = zeros(Lp - 1 + n, 1);            % delayed anti-noise with padding

w = zeros(L, 1);
y = zeros(n, 1);
e = zeros(n, 1);

for k = 1:n
    p = k + Lx - 1;
    xv = xpad(p:-1:p - L + 1);                         % newest first, length L
    xs = xpad(p:-1:p - Ls + 1);                        % newest first, length Ls
    xfpad(k + L - 1) = S_hat(:)' * xs;                 % filtered-reference sample
    xfv = xfpad(k + L - 1:-1:k);                       % newest first, length L

    y(k) = -(w' * xv);                                 % anti-noise (negative: destructive)

    if k > Lc
        yd = y(k - Lc);
    else
        yd = 0;
    end
    q = k + Lp - 1;
    ydpad(q) = yd;
    e(k) = d(k) + S_true(:)' * ydpad(q:-1:q - Lp + 1); % error-mic signal

    w = (1 - leak) * w + (mu / (xfv' * xfv + nlms_eps)) * e(k) * xfv;
end

results.fs = fs;
results.t = t;
results.x = x;
results.d = d;
results.y = y;
results.e = e;
results.w = w;
results.S_true = S_true;
results.S_hat = S_hat;
results.latency_samples = Lc;
results.primary_delay_samples = Dp;
end
