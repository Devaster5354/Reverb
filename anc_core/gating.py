"""
gating.py

Decides whether ANC should be cancelling right now.

Fast-pause / slow-confirm, because the two errors are not equally bad:
  - FAST veto: a cheap 64 ms speech-band check can pause cancellation
    within one ML tick (20 ms) and holds the pause for a hang time
    (like a VAD hangover) so gaps between syllables don't toggle it.
    Wrongly pausing costs a few ms of uncancelled noise.
  - SLOW confirm: only the full 6-feature classifier, agreeing
    GATE_HYSTERESIS_COUNT times in a row, can turn cancellation ON.
    Wrongly cancelling someone's voice is the failure worth avoiding.
Mirrors firmware/src/gate.h exactly.
"""

from . import config as C


def is_cancel_class(class_id: int) -> bool:
    """Cancel everything except quiet and voice."""
    return class_id != C.CLASS_QUIET and class_id != C.CLASS_VOICE


class TwoTierGate:

    def __init__(self, hold_count=C.GATE_HYSTERESIS_COUNT,
                 ratio_thresh=C.FAST_TRIP_RATIO,
                 max_peak=C.FAST_TRIP_MAX_PEAK,
                 hold_ticks=C.FAST_TRIP_HOLD_TICKS):
        self.hold_count = hold_count
        self.ratio_thresh = ratio_thresh
        self.max_peak = max_peak
        self.hold_ticks = hold_ticks
        self.cancel_streak = 0
        self.pass_streak = 0
        self.slow_gate = False        # fail-safe: off until classifier agrees
        self.fast_hold = 0

    @property
    def fast_trip(self) -> bool:
        return self.fast_hold > 0

    @property
    def active(self) -> bool:
        return self.slow_gate and not self.fast_trip

    def update_fast(self, ratio: float, peak_conc: float):
        """Call every ML tick."""
        if ratio > self.ratio_thresh and peak_conc < self.max_peak:
            self.fast_hold = self.hold_ticks
        elif self.fast_hold > 0:
            self.fast_hold -= 1

    def update_slow(self, class_id: int):
        """Call every SLOW_CLASSIFY_EVERY-th ML tick."""
        if is_cancel_class(class_id):
            self.cancel_streak += 1
            self.pass_streak = 0
        else:
            self.pass_streak += 1
            self.cancel_streak = 0

        if not self.slow_gate and self.cancel_streak >= self.hold_count:
            self.slow_gate = True
        if self.slow_gate and self.pass_streak >= self.hold_count:
            self.slow_gate = False
