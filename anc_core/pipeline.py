"""
pipeline.py

The controller (Filtered-x LMS, optional k-step predictor, divergence
guard) and the acoustic plant used to simulate it offline.

Two-phase controller interface, because offline simulation needs it:
  compute_output(ref)  -> anti-noise sample (does not adapt yet)
  adapt(err)           -> given the error that resulted, update weights
Firmware has both ref and err at once (real ADC readings) so it does
both in one call (AncController::process_sample); a simulation can't
know err until it has applied the anti-noise to the simulated plant,
so the plant physics goes in between.

GEOMETRY / CAUSALITY
    ref mic --- ref_to_speaker_m ---> speaker -- speaker_to_error_m --> error mic
  - primary path   = ref mic -> error mic = ref_to_speaker + speaker_to_error
  - secondary path = speaker -> error mic = speaker_to_error
  - the processing budget is the time sound takes to travel
    ref mic -> speaker (ref_to_speaker_m / c). Broadband cancellation
    collapses once the loop latency exceeds it. Rule of thumb:
    required spacing [m] ~= 0.343 * loop_latency [ms].
  - the secondary-path ESTIMATE used for filtered-x must include the
    loop latency. On hardware the PRBS calibration (firmware 'c'
    command + tools/calibrate_secondary_path.py) captures it
    automatically because it runs through the real I2S chain.
"""

from collections import deque
from dataclasses import dataclass

import numpy as np

from . import config as C
from .dsp import (AdaptiveFIR, FixedFIR, LinearPredictor, RollingWindow,
                  secondary_path_duct_model)


@dataclass
class Geometry:
    fs: int = C.SAMPLE_RATE_HZ
    ref_to_speaker_m: float = C.REF_TO_SPEAKER_M
    speaker_to_error_m: float = C.SPEAKER_TO_ERROR_M
    speed_of_sound: float = C.SPEED_OF_SOUND
    loop_latency_ms: float = C.LOOP_LATENCY_MS      # whole firmware+I/O chain

    @property
    def primary_delay_samples(self) -> int:
        d = (self.ref_to_speaker_m + self.speaker_to_error_m) / self.speed_of_sound
        return int(round(d * self.fs))

    @property
    def secondary_delay_samples(self) -> int:
        return int(round(self.speaker_to_error_m / self.speed_of_sound * self.fs))

    @property
    def latency_samples(self) -> int:
        return int(round(self.loop_latency_ms / 1000.0 * self.fs))

    @property
    def budget_ms(self) -> float:
        """Time available to compute + play the anti-noise."""
        return self.ref_to_speaker_m / self.speed_of_sound * 1000.0

    def secondary_true(self) -> np.ndarray:
        return secondary_path_duct_model(self.fs, self.speaker_to_error_m,
                                         self.speed_of_sound)

    def secondary_hat(self, taps=None) -> np.ndarray:
        """Controller's model of speaker->error INCLUDING loop latency."""
        s = np.concatenate([np.zeros(self.latency_samples), self.secondary_true()])
        if taps is not None:
            if len(s) > taps:
                raise ValueError(f"secondary path needs {len(s)} taps, have {taps}")
            s = np.concatenate([s, np.zeros(taps - len(s))])
        return s

    def causal_margin_samples(self, horizon: int = 0) -> int:
        return (self.primary_delay_samples + horizon
                - self.latency_samples - self.secondary_delay_samples)


class DivergenceGuard:
    """Detects an FxLMS blow-up (typically a secondary-path estimate
    that is wrong by more than 90 degrees at some frequency present in
    the noise). Trips when the error-to-reference ratio, smoothed over
    ~12 ms, stays more than GUARD_AMP (1.5) times the UN-CANCELLED ratio
    for GUARD_TRIP_SAMPLES -- i.e. the controller is making things
    clearly worse than doing nothing. Re-convergence after a noise
    change did not false-trip in any benign test (tone change,
    stop/start, level step, tone->broadband, sweep) down to 1.2x.

    The un-cancelled ratio comes from the baseline calibration (ANC
    off): until you run it the guard assumes 1.0.
    Mirrors DivergenceGuard in firmware/src/anc_controller.cpp.
    """

    A_FAST = 0.005

    def __init__(self, amp=C.GUARD_AMP, min_abs=C.GUARD_MIN_ABS,
                 trip_samples=C.GUARD_TRIP_SAMPLES):
        self.amp = amp
        self.min_abs = min_abs
        self.trip_samples = trip_samples
        self.rearm()

    def rearm(self):
        self.ref_f = 0.0
        self.err_f = 0.0
        self.count = 0

    def update(self, ref: float, err: float, uncancelled_ratio: float) -> bool:
        self.ref_f += self.A_FAST * (ref * ref - self.ref_f)
        self.err_f += self.A_FAST * (err * err - self.err_f)

        ratio = np.sqrt(self.err_f / (self.ref_f + 1e-12))
        bad = (ratio > self.amp * uncancelled_ratio
               and np.sqrt(self.err_f) > self.min_abs)
        self.count = self.count + 1 if bad else 0
        return self.count >= self.trip_samples


class AncPipeline:

    def __init__(self, fs=C.SAMPLE_RATE_HZ, fxlms_taps=C.FXLMS_TAPS,
                 predictor_taps=C.PREDICTOR_TAPS,
                 predictor_horizon=C.PREDICTOR_HORIZON,
                 fxlms_mu=C.FXLMS_MU, predictor_mu=C.PREDICTOR_MU,
                 leakage=C.LEAKAGE, secondary_path_hat=None, geometry=None,
                 use_guard=True, hold_samples=C.GUARD_HOLD_SAMPLES,
                 max_trips=C.GUARD_MAX_TRIPS):
        self.fs = fs
        geometry = geometry or Geometry(fs=fs)
        if secondary_path_hat is None:
            secondary_path_hat = geometry.secondary_hat(C.SECONDARY_PATH_TAPS)

        self.predictor = (LinearPredictor(predictor_taps, predictor_horizon, predictor_mu)
                          if predictor_horizon > 0 else None)
        self.fxlms = AdaptiveFIR(fxlms_taps, fxlms_mu, leakage)
        self.secondary_hat = FixedFIR(secondary_path_hat)
        self.filtered_ref = RollingWindow(fxlms_taps)

        self.guard = DivergenceGuard() if use_guard else None
        self.hold_samples = hold_samples
        self.max_trips = max_trips
        self.trips = 0
        self.fault = False
        self._hold = 0

        self.enabled = True
        self._was_active = False
        self.alpha = 0.002
        self.rms_before_ema = 0.0
        self.rms_after_ema = 0.0
        self.baseline_err_rms = 0.0       # 0 => not calibrated
        self.uncancelled_ratio = 1.0
        self._last_ref = 0.0

    # ---- control surface ----
    def set_enabled(self, enabled: bool):
        self.enabled = enabled

    def set_baseline(self, ref_rms: float, err_rms: float):
        """Levels measured with ANC OFF (firmware: 2 s calibration)."""
        self.baseline_err_rms = max(err_rms, 1e-9)
        self.uncancelled_ratio = max(err_rms / max(ref_rms, 1e-9), 1e-3)

    def clear_fault(self):
        self.fault = False
        self.trips = 0
        self._hold = 0

    @property
    def active(self) -> bool:
        return self.enabled and self._hold == 0 and not self.fault

    # ---- per-sample ----
    def compute_output(self, ref_raw: float) -> float:
        self._last_ref = ref_raw
        r = self.predictor.step(ref_raw) if self.predictor else ref_raw

        # Keep the controller's input history and the filtered-reference
        # window running even while paused, so they are warm the moment
        # cancellation resumes (a cold window + large error = blow-up).
        self.fxlms.push(r)
        self.filtered_ref.push(self.secondary_hat.process(r))

        act = self.active
        if act and not self._was_active and self.guard:
            self.guard.rearm()          # new baseline after a pause
        self._was_active = act
        if not act:
            return 0.0
        return -self.fxlms.output()     # negative: destructive interference

    def adapt(self, err_raw: float) -> dict:
        if self._was_active:
            self.fxlms.adapt(err_raw, self.filtered_ref.window())
            if self.guard and self.guard.update(self._last_ref, err_raw,
                                                self.uncancelled_ratio):
                self._trip()
        if self._hold > 0:
            self._hold -= 1

        self.rms_before_ema += self.alpha * (self._last_ref ** 2 - self.rms_before_ema)
        self.rms_after_ema += self.alpha * (err_raw ** 2 - self.rms_after_ema)
        rb = float(np.sqrt(self.rms_before_ema))
        ra = float(np.sqrt(self.rms_after_ema))
        calibrated = self.baseline_err_rms > 0.0
        pct = (float(np.clip((1 - ra / self.baseline_err_rms) * 100, 0, 100))
               if calibrated else 0.0)
        return {
            "rms_before": rb, "rms_after": ra,
            "attenuation_db": 20 * np.log10((rb + 1e-9) / (ra + 1e-9)),
            "percent_cancelled": pct, "calibrated": calibrated,
            "guard_trips": self.trips, "fault": self.fault,
        }

    def _trip(self):
        self.trips += 1
        self.fxlms.reset()
        self.filtered_ref.clear()
        self.secondary_hat.history.clear()
        self._hold = self.hold_samples
        if self.trips >= self.max_trips:
            self.fault = True
        if self.guard:
            self.guard.rearm()


def simulate_closed_loop(x, pipeline, geometry, enabled=None,
                         ref_noise_rms=0.0, err_noise_rms=0.0, seed=0):
    """Offline closed-loop simulation of the duct.

    x          : clean noise at the reference mic
    enabled    : optional per-sample bool array (the gate)
    *_noise_rms: mic self-noise added to what the controller SEES
                 (the true acoustic residual `e_true` is noise-free)
    Returns (e_true, e_meas, d).
    """
    rng = np.random.default_rng(seed)
    n = len(x)
    Dp = geometry.primary_delay_samples
    d = np.concatenate([np.zeros(Dp), x[:n - Dp]])

    plant = FixedFIR(geometry.secondary_true())
    lat = geometry.latency_samples
    line = deque([0.0] * lat, maxlen=lat) if lat > 0 else None

    e_true = np.zeros(n)
    e_meas = np.zeros(n)

    for i in range(n):
        if enabled is not None:
            pipeline.set_enabled(bool(enabled[i]))

        ref_seen = x[i] + (ref_noise_rms * rng.standard_normal() if ref_noise_rms else 0.0)
        y = pipeline.compute_output(ref_seen)

        if line is not None:
            delayed = line[0]
            line.append(y)
        else:
            delayed = y

        e_true[i] = d[i] + plant.process(delayed)
        e_meas[i] = e_true[i] + (err_noise_rms * rng.standard_normal() if err_noise_rms else 0.0)
        pipeline.adapt(e_meas[i])

    return e_true, e_meas, d
