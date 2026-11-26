# Reverb: adaptive active noise cancellation for a duct

Cancels steady, low-frequency noise (fans, HVAC, motor whine) with a
Filtered-x LMS controller on an ESP32-S3, and deliberately leaves human
speech alone. Software-complete and tested without hardware; the
hardware bring-up and every real-world number are still to be done.

Read `docs/Integration_plan.md` first. It has the wiring, parts, expected
metrics and bring-up order.

## Run it now (no hardware, no MATLAB)

    pip install -r requirements.txt
    python run_end_to_end_demo.py                 # mixed signal -> gate -> closed-loop duct sim
    python dashboard/replay_server.py             # then open dashboard/index.html,
                                                  # connect to ws://localhost:8765/
    streamlit run analytics/app.py
    python analytics/generate_research_plots.py --mat exports/mat/demo_telemetry.mat

## Verify (all of these ran clean when this package was assembled)

    python tools/check_config_sync.py             # firmware / Python / MATLAB constants agree
    python tools/compare_native.py                # C++ firmware core vs Python, sample by sample (needs g++, make)
    make -C native syntax                         # compile-check ESP-only files against stub headers
    python tools/calibrate_secondary_path.py --selftest
    python analytics/comparative_analysis.py      # after matlab/run_all.m: MATLAB vs Python

## Structure

    anc_core/        Python reference: controller, plant, features, gate, classifier
    firmware/        ESP32-S3 (PlatformIO): audio, controller, features, gate, telemetry
    native/          laptop build of the firmware DSP core for parity tests (+ stub headers)
    matlab/          digital twin (mirrors the Python loop)
    ml/              train the classifier / regressor, export to firmware
    tools/           sweeps, reports, calibration, parity tests, config check, demo data
    analytics/       Streamlit app, report figures, MATLAB-vs-Python check
    dashboard/       live web dashboard + replay server
    docs/            Integration_plan.md

Python 3.9+, numpy, scipy, scikit-learn, pandas, matplotlib. Optional:
websockets + streamlit + plotly (dashboard / analytics), pyserial
(calibration over USB), g++ and make (native parity tests), MATLAB with
the Signal Processing Toolbox (digital twin), PlatformIO (firmware).
