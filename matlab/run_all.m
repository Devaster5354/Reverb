% RUN_ALL.M -- Reverb MATLAB digital twin, end to end.
%
%   >> cd matlab; run_all
%
% Simulates the duct (ref mic -> speaker -> error mic) with the same
% Filtered-x LMS controller, loop latency and secondary path as the
% Python reference (anc_core/) and the ESP32 firmware, writes
% exports/mat/{telemetry,anc_sim_results}.mat and the report figures.
%
% The numeric params below are checked against firmware/src/config.h and
% anc_core/config.py by `python tools/check_config_sync.py` -- keep each
% on its own `params.name = number;` line.
%
% NOTE: this file has NOT been executed by its author (no MATLAB license
% in the environment it was written in). It mirrors the tested Python
% loop line for line; the first thing to run after pulling it is
% `python analytics/comparative_analysis.py`, which re-runs the same
% input through Python and reports how closely the two agree.

clc; clear; close all;

here = fileparts(mfilename('fullpath'));
addpath(here);
export_dir = fullfile(here, '..', 'exports', 'mat');
if ~exist(export_dir, 'dir'), mkdir(export_dir); end

disp('================================');
disp('REVERB DIGITAL TWIN');
disp('================================');

%% PARAMETERS (keep in sync with firmware/src/config.h)

params.fs = 16000;
params.mu = 0.02;
params.L = 48;
params.leakage = 1e-5;
params.eps = 1e-3;
params.secondary_path_taps = 160;

params.ref_to_speaker_m = 1.7;
params.speaker_to_error_m = 0.2;
params.loop_latency_ms = 4.0;
params.speed_of_sound = 343;

% simulation-only (not mirrored in firmware)
params.duration = 8;
params.noise_type = 'tonal';      % tonal | band | hvac_hum | traffic | machinery | realistic_mix

%% CAUSALITY CHECK

causality = duct_causality_check(params.ref_to_speaker_m, ...
    params.loop_latency_ms, params.speed_of_sound);

fprintf('Causal budget (ref mic -> speaker): %.2f ms, loop latency assumed: %.2f ms -> margin %.2f ms\n', ...
    causality.budget_ms, params.loop_latency_ms, causality.margin_ms);
fprintf('Minimum causal ref-mic spacing for this latency: %.2f m (using %.2f m)\n', ...
    causality.min_spacing_m, params.ref_to_speaker_m);
if ~causality.is_causal
    warning(['NON-CAUSAL: broadband cancellation will be poor (tonal noise can still ' ...
             'cancel). Increase ref_to_speaker_m or reduce loop latency.']);
end

%% SIMULATION

disp('Running closed-loop simulation...');
sim = anc_core_simulation(params);

%% ANALYSIS

[freq, mag, ~, ~, spectral] = fft_analysis(sim.x, params.fs);
metrics = residual_analysis(sim.e, params.fs);
settle_s = 2;   % ignore the first 2 s (convergence) for the headline numbers
[attenuation_db, dbfs_before, dbfs_after, peak_before, peak_after, rms_before, rms_after] = ...
    attenuation_metrics(sim.d, sim.e, params.fs, settle_s);

fprintf('\nAttenuation after %d s settling: %.2f dB  (RMS %.4f -> %.4f)\n', ...
    settle_s, attenuation_db, rms_before, rms_after);

%% EXPORT (flat struct: scipy.io.loadmat reads every field as a variable)

telemetry = struct();
telemetry.fs = params.fs;
telemetry.t = sim.t;
telemetry.x = sim.x;
telemetry.d = sim.d;
telemetry.e = sim.e;
telemetry.freq = freq;
telemetry.mag = mag;
telemetry.dominant_frequency_hz = spectral.dominant_frequency;
telemetry.convergence = metrics.convergence;
telemetry.rms_error = metrics.rms_error;
telemetry.max_error = metrics.max_error;
telemetry.attenuation_db = attenuation_db;
telemetry.dbfs_before = dbfs_before;
telemetry.dbfs_after = dbfs_after;
telemetry.peak_before = peak_before;
telemetry.peak_after = peak_after;
telemetry.rms_before = rms_before;
telemetry.rms_after = rms_after;
telemetry.ref_to_speaker_m = params.ref_to_speaker_m;
telemetry.loop_latency_ms = params.loop_latency_ms;
export_metrics(telemetry, export_dir);

% Everything analytics/comparative_analysis.py needs to replay this run in Python.
raw = struct();
raw.fs = params.fs;
raw.x = sim.x;
raw.d = sim.d;
raw.e = sim.e;
raw.S_true = sim.S_true;
raw.S_hat = sim.S_hat;
raw.latency_samples = sim.latency_samples;
raw.primary_delay_samples = sim.primary_delay_samples;
raw.L = params.L;
raw.mu = params.mu;
raw.leakage = params.leakage;
raw.eps = params.eps;
save(fullfile(export_dir, 'anc_sim_results.mat'), '-struct', 'raw');

%% STARTER FILE FOR THE HARDWARE TRIAL CAMPAIGN
% One row per measured trial; ml/train_models.py --trials reads this format.

csv_dir = fullfile(here, '..', 'exports', 'csv');
if ~exist(csv_dir, 'dir'), mkdir(csv_dir); end
fid = fopen(fullfile(csv_dir, 'attenuation_trials_template.csv'), 'w');
fprintf(fid, 'dominant_freq_hz,rms_level,noise_class,measured_attenuation_percent\n');
fprintf(fid, '%.2f,%.4f,%s,%.2f\n', spectral.dominant_frequency, rms_before, 'hvac_hum', ...
    (1 - rms_after / rms_before) * 100);
fclose(fid);

%% FIGURES

reverb_graph_builder(export_dir);

disp('================================');
disp('DONE -- next: python analytics/comparative_analysis.py');
disp('================================');
