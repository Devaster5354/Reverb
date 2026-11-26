"""
anc_core

Pure-Python reference implementation of the Reverb signal chain:
Filtered-x LMS controller (optional k-step predictor), acoustic plant
simulation, feature extraction, two-tier voice gating, divergence guard.

It exists so the WHOLE pipeline can be run, swept and demonstrated
without hardware or MATLAB, and so the C++ firmware and the MATLAB
digital twin have an independent implementation to be checked against
(tools/compare_native.py, analytics/comparative_analysis.py).

Single source of truth for constants: anc_core/config.py, which must
stay in sync with firmware/src/config.h (tools/check_config_sync.py
verifies this, and checks matlab/run_all.m too).
"""
