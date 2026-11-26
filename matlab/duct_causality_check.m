function result = duct_causality_check(ref_to_speaker_m, loop_latency_ms, c)
% DUCT_CAUSALITY_CHECK  Is there enough acoustic head start for the loop?
%
% Feedforward ANC only works if the anti-noise can be computed and played
% before the noise it must cancel reaches the speaker. The reference mic
% hears the noise ref_to_speaker_m / c seconds before it reaches the
% speaker, so THAT (not the whole duct length) is the processing budget:
% mic filter + DMA in + compute + DMA out + amp must fit inside it.
% Rule of thumb: required spacing [m] ~= 0.343 * loop_latency [ms].

if nargin < 3, c = 343; end

result.budget_ms = ref_to_speaker_m / c * 1000;
result.margin_ms = result.budget_ms - loop_latency_ms;
result.min_spacing_m = loop_latency_ms / 1000 * c;
result.is_causal = result.margin_ms >= 0;
end
