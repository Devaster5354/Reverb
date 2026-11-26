# Reverb: integration plan, wiring, and expected performance

## 0. What has and hasn't been verified

| Part | State |
|---|---|
| Python reference (`anc_core/`, demo, tools, ML pipeline) | Run end to end; every table below comes from it |
| Firmware DSP core (filters, controller, guard, features, gate, exported classifier) | Compiled natively and matched against Python: controller residual agrees to ~1e-5 of primary RMS, the divergence guard trips identically, all 8 features agree to ~1e-5, the exported `ml_models.h` makes the same decision as Python on 30/30 windows (`tools/compare_native.py`) |
| ESP-only firmware (`main`, `audio_io`, `telemetry`, `display`) | Passes `make -C native syntax` against stub headers (catches inconsistencies between the project's own files). **Never built with the real ESP32 toolchain or libraries, never run on a board.** Expect small API-version fixes on the first `pio run` |
| MATLAB twin | **Never executed** (no MATLAB where it was written). Line-for-line mirror of the tested Python loop. First thing to run: `matlab/run_all.m`, then `python analytics/comparative_analysis.py` |
| Replay server / dashboard | Frame logic and JS syntax checked; not run live (no `websockets` package in the build environment) |
| Everything on real hardware, real speech, real rooms | **Not done.** All numbers below are simulation unless stated |

## 1. Run it

    python run_end_to_end_demo.py
    python dashboard/replay_server.py       # dashboard/index.html -> ws://localhost:8765/
    streamlit run analytics/app.py

`run_end_to_end_demo.py` builds a quiet / hum / voice / traffic / voice / machinery / hum
signal, bootstraps a classifier from synthetic examples (or loads
`ml/trained_model.json` if you have trained one), runs the two-tier voice gate, and
simulates the duct closed loop with loop latency, secondary path, mic noise and the
divergence guard. `--ref-to-speaker 0.7` shows what a too-short spacing does.

## 2. Hardware

### Wiring (ESP32-S3-DevKitC-1; pins are in `firmware/src/config.h`)

| Signal | From | To |
|---|---|---|
| 3V3 | ESP32 3V3 | INMP441 #1 VDD, INMP441 #2 VDD, OLED VCC |
| 5V | ESP32 5V (USB-C) | MAX98357A VIN |
| GND | ESP32 GND | every GND; the speaker is never grounded |
| Mic bit clock | GPIO4 | SCK on both mics (one shared net) |
| Mic word select | GPIO5 | WS on both mics |
| Mic data | GPIO6 | SD on both mics |
| Reference mic channel | INMP441 #1 L/R | GND (left slot) |
| Error mic channel | INMP441 #2 L/R | 3V3 (right slot) |
| Amp bit clock / frame clock / data | GPIO15 / GPIO16 / GPIO17 | BCLK / LRC / DIN |
| Amp mute | GPIO7 | SD_MODE (high = on, low = muted; firmware drives it) |
| Speaker | MAX98357A OUT+ / OUT- | speaker terminals |
| I2C | GPIO8 / GPIO9 | OLED SDA / SCL (0x3C) |
| Scope trigger | GPIO18 | only used by `LOOPBACK_TEST` |

Notes: bridge-tied output, so neither speaker terminal goes to ground. Leave the amp GAIN
pin open (9 dB). Use a 5 V / 2 A supply with 470-1000 uF across the amp VIN/GND, plus
10 uF and 0.1 uF ceramics at VIN and 0.1 uF at each mic VDD. Keep the three mic-bus wires
under ~15 cm. If reference and error arrive swapped on your board set `SWAP_MIC_CHANNELS 1`.
Verify the GPIO choices against your board revision (they avoid strapping, USB, UART0 and
octal-PSRAM pins).

### Parts

ESP32-S3-DevKitC-1 (N8R8 or N16R8), 2x INMP441 breakout, 1x MAX98357A breakout, one 4 ohm
speaker of 2.5-3 in (64-77 mm), 5 W or more, in a sealed box (a 40 mm speaker has almost no
output below a few hundred Hz), SSD1306 0.96 in I2C OLED, the capacitors above, perfboard,
USB-C cable and supply. About 2 m of 80-100 mm PVC pipe (see section 3). Noise source: a
phone or Bluetooth speaker is simplest. Borrow an oscilloscope or a two-channel recorder for
the latency test.

### Acoustic layout

    ref mic --- 1.7 m ---> anti-noise speaker --- 0.2 m ---> error mic

Mic ports facing the airflow axis, behind foam; keep them out of direct fan blast.

## 3. Latency and causality: the number that decides everything

Feedforward ANC only works if the anti-noise can be computed and played before the noise it
cancels reaches the speaker. The reference mic hears the noise `ref_to_speaker / c` earlier,
so **that spacing, not the whole duct, is the processing budget**:

    required ref-mic -> speaker spacing  ~=  0.343 m  x  loop latency [ms]

Loop latency at 16 kHz (estimates by arithmetic; the INMP441 figure is from its datasheet):

| Term | Value |
|---|---|
| INMP441 internal filter | 17.2 / fs = 1.08 ms at 16 kHz (0.36 ms at 48 kHz) |
| Input DMA wait | 0.5-1 ms (16 samples) |
| Block compute | 0.1-0.4 ms |
| Output DMA queue | 1-3 ms (3 buffers of 16 samples) |
| **Total** | **~2.7-5.5 ms** (the code assumes 4.0 ms) |

This is an estimate. **Measure it**: set `LOOPBACK_TEST 1`, record a click at the reference
mic and the speaker output on a scope/recorder (GPIO18 toggles on the click as seen by the
firmware); the offset is the real loop latency. `block_us_avg/max` in the telemetry is CPU
time per block, NOT end-to-end latency.

## 4. Expected performance (simulation, `tools/latency_sweep.py`, `tools/gate_report.py`)

Conditions: 5 s runs, attenuation over the last 2 s, mic self-noise about -42 dB, exactly
known secondary path unless stated, ideal speaker and mics, single seed (a few dB of
run-to-run variation: read the shape, not the decimals). Tonal = 240 Hz plus two harmonics;
band = noise in 150-500 Hz.

**Scenarios**

| | Fs | Spacing | Loop latency | Budget | Tonal | Band 150-500 Hz |
|---|---|---|---|---|---|---|
| A | 16 kHz | 0.7 m | 4.0 ms | 2.04 ms | 30.7 dB | -0.5 dB |
| B (default) | 16 kHz | 1.7 m | 4.0 ms | 4.96 ms | 31.6 dB | 34.1 dB |
| C | 16 kHz | 1.7 m | 2.7 ms (best est.) | 4.96 ms | 31.7 dB | 31.6 dB |
| D | 16 kHz | 1.7 m | 5.5 ms (worst est.) | 4.96 ms | 28.2 dB | 5.7 dB |
| E | 32 kHz | 0.7 m | 2.6 ms | 2.04 ms | 29.0 dB | 4.5 dB |
| F | 48 kHz | 0.7 m | 1.9 ms | 2.04 ms | 30.5 dB | 27.1 dB |
| G | 48 kHz | 1.0 m | 1.9 ms | 2.92 ms | 31.6 dB | 31.7 dB |

Tonal noise cancels even when the loop is non-causal (it is predictable); broadband noise
collapses once latency exceeds the budget. The cheapest fix is the spacing (B), not code.

**Attenuation vs loop latency** (16 kHz, 0.7 m spacing, budget 2.04 ms)

| Latency | 0.5 | 1.5 | 2.0 | 2.5 | 3.5 | 5.0 ms |
|---|---|---|---|---|---|---|
| Tonal | 31.2 | 31.5 | 28.4 | 28.4 | 29.8 | 30.8 dB |
| Band 150-500 Hz | 34.0 | 32.1 | 18.9 | 7.0 | 3.5 | -1.0 dB |

**How accurate the secondary-path model must be** (tonal, 16 kHz; estimate late by k samples)

| k (samples) | 0 | 4 (0.25 ms) | 6 | 8 | 16 |
|---|---|---|---|---|---|
| Guard off | 31.6 | 31.4 | 9.8 | -55.0 | -1789 dB |
| Guard on | 31.6 | 31.4 | 9.8 | -0.4 (1 trip) | 0.0 (3 trips, fault latched) |

Negative = the residual is louder than doing nothing. This is why the secondary path is
identified THROUGH the device (`tools/calibrate_secondary_path.py`), not on a laptop, and
why the divergence guard exists: it trips when the error stays above 1.5x the un-cancelled
level for 20 ms, resets the weights, and after 3 trips latches ANC off and mutes the amp
(`clear_fault` from the dashboard or serial `f`). It did not false-trip on a tone change,
noise stop/start, level step, tone-to-broadband switch or a swept tone.

**The k-step predictor does not help**, so `PREDICTOR_HORIZON` is 0 (bypassed):

| Latency | H=0 tonal / band | H=4 | H=8 |
|---|---|---|---|
| 1.5 ms | 31.5 / 32.1 | 28.1 / 22.0 | 28.9 / 11.8 |
| 2.5 ms | 28.4 / 7.0 | 18.6 / 8.7 | 14.4 / 7.7 |
| 3.5 ms | 29.8 / 3.5 | 21.9 / 4.0 | 16.8 / 2.5 |

**Mixed-signal demo (`run_end_to_end_demo.py`, default settings)**

| Segment | True | Detected | ANC on | Whole segment | While active |
|---|---|---|---|---|---|
| 0 | quiet | quiet | 0.0% | - | - |
| 1 | hvac_hum | hvac_hum | 90.0% | 9.7 dB | 20.1 dB |
| 2 | voice | voice | 2.7% | 0.4 dB | 5.1 dB |
| 3 | traffic | traffic | 88.7% | 10.1 dB | 28.6 dB |
| 4 | voice | voice | 2.0% | 0.1 dB | 4.8 dB |
| 5 | machinery | hvac_hum | 90.0% | 9.8 dB | 21.6 dB |
| 6 | hvac_hum | hvac_hum | 100.0% | 24.5 dB | 24.5 dB |

Overall 21.1 dB while ANC was active; ANC was on during 2.4% of true-voice samples (the first
~40 ms before the veto). "Whole segment" is lower because ANC is deliberately off for ~0.3 s
until the slow classifier confirms a cancel-class noise. Segment 5 was called hvac_hum:
both are cancel classes, so the gate is unaffected.

**Voice gate (synthetic signals only: "voice" here is modulated noise, not speech)**

| Metric | Value |
|---|---|
| Fast veto trips on voice-like / hum / traffic / machinery windows | 100% / 0% / 0% / 0% |
| Pure machinery tones 150-800 Hz tripped | 0 of 27 |
| Voice onset -> ANC paused (fast veto + slow) | 52 ms (40-60) |
| Voice onset -> ANC paused (slow classifier alone) | 484 ms (460-540) |
| Voice end -> ANC resumed | 308 ms (300-320; the veto's hang time is deliberate) |
| Gate pauses during steady hum / traffic / machinery | 0.0% of the time |
| Held-out accuracy on the same synthetic generators | 99.0% (says nothing about real audio) |

The veto fires when speech-band (300-3400 Hz) energy is high AND spread across many bins
(peak concentration < 0.2). Without the spread condition a 350 Hz motor whine tripped it.
Thresholds are uncalibrated on real recordings.

### What to expect on real hardware (engineering estimates, NOT measurements)

| Band | Expected attenuation at the error mic |
|---|---|
| Tonal, 150-600 Hz | 10-20 dB |
| Broadband 150-500 Hz, if causal | 5-12 dB |
| Broadband, if non-causal | 0-3 dB, possibly negative |
| Below ~100-150 Hz | little or none (the INMP441's own -3 dB corner is 60 Hz, and small speakers have almost no low-frequency output) |
| Above ~700 Hz-1 kHz | none, by design |

Benefit exists only near the error mic. Pick a demo noise between 150 and 500 Hz.

## 5. Bring-up order

1. `python tools/check_config_sync.py`, `python tools/compare_native.py`, `make -C native syntax`.
2. Run `matlab/run_all.m` and `python analytics/comparative_analysis.py` (never executed so far).
3. Wire the board, `pio run -t upload`. Fix any API-version errors. Expect `driver/i2s.h`
   deprecation warnings; `platformio.ini` pins a platform that has it.
4. `LOOPBACK_TEST 1`: confirm both mics work, check the channel order, **measure the loop
   latency**. Set the ref-mic spacing to at least `0.343 m x latency`.
5. Secondary path, noise source OFF: close the serial monitor, then
   `python tools/calibrate_secondary_path.py --serial <port>`. Check "fit quality" and "first
   significant tap" (it should be near your measured latency). Rebuild and flash.
6. Noise source ON, ANC off: click "Calibrate baseline" (or serial `b`). Then the "Cancelled"
   figure and the guard's reference level are real.
7. Record real clips of each class through the real rig into `data/<class>/` (include real
   speech), then `ml/extract_features.py` and `ml/train_models.py` (writes `ml_models.h`
   and `trained_model.json`). Until you flash a trained model the gate never opens, by design.
8. Retune `FAST_TRIP_RATIO` / `FAST_TRIP_MAX_PEAK` on real speech and your noises.
9. Log attenuation trials into `attenuation_trials.csv` (template written by `run_all.m`) and
   retrain for the expected-% regressor.

## 6. Known limitations

* Speech over loud hum: the speech-band ratio is measured against total energy, so strong
  low-frequency hum can mask quiet speech from the fast veto; the slow classifier is the
  fallback. The controller also isn't band-limited, so it can partially cancel low voice
  harmonics that reach the reference mic.
* The modulation-index feature (3-8 Hz) can mistake machinery that cycles in that range for
  speech; it is one of six features for that reason.
* Loop latency, the secondary path and the amp's internal delay are measured on the rig, not
  here. MAX98357A latency was not in the datasheet text this package was built from.
* Per-sample compute on the ESP32-S3 is an estimate; `block_us_avg/max` and `blocks_late`
  in the telemetry tell you the truth. At 32/48 kHz the load grows 2-3x.
* `esp-dsp` SIMD routines are not used (their exact API could not be verified without the
  toolchain). The contiguous `RollingWindow` layout makes that a drop-in later.
* MATLAB twin has no divergence guard and no gate; it validates the acoustic physics.
