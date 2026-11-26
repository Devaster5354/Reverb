"""
config.py

Constants shared with firmware/src/config.h and matlab/run_all.m.
`python tools/check_config_sync.py` fails if they drift apart -- the
original codebase had MATLAB at mu=0.01 and firmware at mu=0.02 for
weeks without anyone noticing.
"""

# ---- audio ----
SAMPLE_RATE_HZ = 16000

# ---- controller ----
FXLMS_TAPS = 48
FXLMS_MU = 0.02
LEAKAGE = 1e-5
NLMS_EPS = 1e-3                    # normalisation floor: stops a giant update when the window is cold
SECONDARY_PATH_TAPS = 160          # must cover loop latency + acoustic path
PREDICTOR_TAPS = 16
PREDICTOR_HORIZON = 0              # 0 = predictor bypassed (did not help in simulation)
PREDICTOR_MU = 0.05

# ---- geometry / latency assumptions (simulation only) ----
SPEED_OF_SOUND = 343.0
REF_TO_SPEAKER_M = 1.7             # reference mic -> anti-noise speaker
SPEAKER_TO_ERROR_M = 0.2           # anti-noise speaker -> error mic
LOOP_LATENCY_MS = 4.0              # mic-in -> speaker-out, whole chain (estimate!)

# ---- features / gating ----
FEATURE_WINDOW_SAMPLES = 8192
FAST_WINDOW_SAMPLES = 1024
ML_TASK_PERIOD_MS = 20
SLOW_CLASSIFY_EVERY = 2            # slow classifier runs every Nth ML tick
GATE_HYSTERESIS_COUNT = 3          # consecutive agreeing slow reads to resume
FAST_TRIP_RATIO = 0.35             # speech-band energy ratio threshold
FAST_TRIP_MAX_PEAK = 0.20          # ...and band energy must be spread out
FAST_TRIP_HOLD_TICKS = 15          # hang time after last trip (15 x 20 ms)

NUM_NOISE_CLASSES = 5
NUM_ML_FEATURES = 6
CLASS_NAMES = ["quiet", "hvac_hum", "traffic", "machinery", "voice"]
CLASS_QUIET = 0
CLASS_VOICE = 4
FEATURE_NAMES = [
    "dominant_freq_hz", "spectral_flatness", "periodicity_score",
    "band_energy_ratio", "rms_level", "modulation_index",
]

# ---- divergence guard ----
GUARD_AMP = 1.5                    # trip if error stays > 1.5x the un-cancelled level (worse than doing nothing)
GUARD_MIN_ABS = 0.01
GUARD_TRIP_SAMPLES = 320
GUARD_HOLD_SAMPLES = 8000
GUARD_MAX_TRIPS = 3
