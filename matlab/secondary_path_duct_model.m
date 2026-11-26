function S = secondary_path_duct_model(fs, speaker_to_error_m, speed_of_sound, reflection_coeff)
% SECONDARY_PATH_DUCT_MODEL  Anti-noise speaker -> error mic impulse response.
%
% Propagation delay over speaker_to_error_m, plus one reflection off the
% open end, smoothed by a short speaker-response kernel. Port of
% anc_core/dsp.py:secondary_path_duct_model (fir1(8, 0.35) here equals
% scipy firwin(9, 0.35) there). Returns a ROW vector.
%
% The length is speaker -> error mic ONLY -- not the whole duct, and not
% the reference-mic -> speaker head start that governs causality.

if nargin < 4, reflection_coeff = 0.3; end

delay = round(speaker_to_error_m / speed_of_sound * fs);
refl = round(2 * speaker_to_error_m / speed_of_sound * fs);
refl = max(refl, delay + 1);

S = zeros(1, refl + 1);
S(delay + 1) = 1.0;
S(refl + 1) = S(refl + 1) + reflection_coeff;

S = conv(S, fir1(8, 0.35));
S = S / max(abs(S));
end
