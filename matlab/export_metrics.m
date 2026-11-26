function export_metrics(telemetry, export_dir)
% EXPORT_METRICS  Save the telemetry struct as exports/mat/telemetry.mat.
% '-struct' stores each field as its own top-level variable, which is what
% scipy.io.loadmat (dashboard/replay_server.py, analytics/) expects.
% Keep the struct flat (no nested structs) so loadmat stays simple.

if ~exist(export_dir, 'dir'), mkdir(export_dir); end
save(fullfile(export_dir, 'telemetry.mat'), '-struct', 'telemetry');
fprintf('telemetry exported to %s\n', fullfile(export_dir, 'telemetry.mat'));
end
