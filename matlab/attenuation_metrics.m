function [attenuation_db, dbfs_before, dbfs_after, peak_before, peak_after, rms_before, rms_after] = ...
        attenuation_metrics(d, e, fs, settle_s)
% ATTENUATION_METRICS  Level of the un-cancelled primary noise d at the
% error mic versus the residual e, after the first settle_s seconds
% (adaptive-filter convergence is excluded from the headline number).
%
% There is deliberately no "SNR before/after": with a single noise source
% there is no separate signal, so any SNR here would just be this
% attenuation under another name.

if nargin < 4, settle_s = 2; end

k0 = min(numel(d) - 1, round(settle_s * fs) + 1);
d = d(k0:end);
e = e(k0:end);

rms_before = sqrt(mean(d .^ 2));
rms_after = sqrt(mean(e .^ 2));
peak_before = max(abs(d));
peak_after = max(abs(e));

attenuation_db = 20 * log10((rms_before + 1e-12) / (rms_after + 1e-12));
dbfs_before = 20 * log10(rms_before + 1e-12);
dbfs_after = 20 * log10(rms_after + 1e-12);
end
