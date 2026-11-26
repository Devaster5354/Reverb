"""
app.py -- Reverb analytics dashboard (Streamlit).

    pip install streamlit plotly
    streamlit run analytics/app.py

Loads REAL telemetry: MATLAB's exports/mat/telemetry.mat or the Python
demo's exports/mat/demo_telemetry.mat. The old version synthesised its own
noise and hardcoded SNR / latency; this one computes every number from the
file and says so if there is no file.
"""

import os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import scipy.io
import streamlit as st

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MAT_DIR = os.path.join(ROOT, "exports", "mat")
CLASS_NAMES = ["quiet", "hvac_hum", "traffic", "machinery", "voice"]

st.set_page_config(page_title="Reverb analytics", layout="wide")
st.title("Reverb analytics")

sources = {
    "Python mixed-signal demo (demo_telemetry.mat)": os.path.join(MAT_DIR, "demo_telemetry.mat"),
    "MATLAB digital twin (telemetry.mat)": os.path.join(MAT_DIR, "telemetry.mat"),
}
sources = {k: v for k, v in sources.items() if os.path.exists(v)}
if not sources:
    st.warning("No telemetry yet. Run `python run_end_to_end_demo.py` (or `matlab/run_all.m`) and reload.")
    st.stop()

label = st.selectbox("Data source", list(sources))
m = scipy.io.loadmat(sources[label], squeeze_me=True)

fs = int(m["fs"]) if "fs" in m else 16000
x = np.asarray(m["x"]).ravel()
e = np.asarray(m["e"]).ravel()
d = np.asarray(m["d"]).ravel() if "d" in m else x
t = np.arange(len(x)) / fs
has_gate = "gate_active" in m and "predicted_class" in m
gate = np.asarray(m["gate_active"]).ravel().astype(bool) if has_gate else np.ones(len(x), bool)


def rms(v):
    return float(np.sqrt(np.mean(np.square(v)))) if len(v) else 0.0


settle = st.slider("Ignore first N seconds after ANC starts (convergence)", 0.0, 3.0, 0.5, 0.25)
active = gate.copy()
if has_gate and settle > 0:   # drop the first `settle` s of every active run
    run_start = np.flatnonzero(np.diff(np.r_[0, gate.astype(int)]) == 1)
    for s in run_start:
        active[s:s + int(settle * fs)] = False
elif not has_gate:
    active[:int(settle * fs)] = False

rb, ra = rms(d[active]), rms(e[active])
att = 20 * np.log10((rb + 1e-12) / (ra + 1e-12)) if active.any() else float("nan")

c = st.columns(4)
c[0].metric("Attenuation (settled, ANC active)", f"{att:.1f} dB")
c[1].metric("RMS reduction", f"{(1 - ra / (rb + 1e-12)) * 100:.1f}%")
c[2].metric("Time ANC active", f"{100 * gate.mean():.0f}%" if has_gate else "n/a (no gate in this run)")
if has_gate and "ground_truth_class" in m:
    voice = np.asarray(m["ground_truth_class"]).ravel() == 4
    c[3].metric("ANC on during true voice", f"{100 * gate[voice].mean():.1f}%" if voice.any() else "n/a")
st.caption("Attenuation compares the un-cancelled primary noise at the error mic with the residual, only "
           "while ANC was active and after the settling time. Voice/quiet segments are deliberately left alone.")

n6 = min(len(t), 6 * fs)
fig = go.Figure()
fig.add_trace(go.Scatter(x=t[:n6], y=d[:n6], name="Primary at error mic"))
fig.add_trace(go.Scatter(x=t[:n6], y=e[:n6], name="Residual"))
fig.update_layout(title="Time domain (first 6 s)", xaxis_title="s", yaxis_title="amplitude")
st.plotly_chart(fig, use_container_width=True)

if has_gate:
    st.subheader("Gate decisions")
    pred = np.asarray(m["predicted_class"]).ravel().astype(int)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=t, y=pred, name="Predicted class", line_shape="hv"))
    if "ground_truth_class" in m:
        fig.add_trace(go.Scatter(x=t, y=np.asarray(m["ground_truth_class"]).ravel(),
                                 name="Ground truth", line=dict(dash="dot"), line_shape="hv"))
    fig.add_trace(go.Scatter(x=t, y=gate.astype(int) * 4, name="ANC on (scaled)", opacity=0.4, line_shape="hv"))
    if "fast_trip" in m:
        fig.add_trace(go.Scatter(x=t, y=np.asarray(m["fast_trip"]).ravel() * 3.5, name="Fast voice veto (scaled)",
                                 opacity=0.4, line_shape="hv"))
    fig.update_layout(yaxis=dict(tickmode="array", tickvals=list(range(5)), ticktext=CLASS_NAMES))
    st.plotly_chart(fig, use_container_width=True)
    if "ground_truth_class" in m:
        st.metric("Per-sample class accuracy (synthetic signals)",
                  f"{100 * np.mean(pred == np.asarray(m['ground_truth_class']).ravel()):.1f}%")

fr = np.fft.rfftfreq(len(x), 1 / fs)
fig = go.Figure()
fig.add_trace(go.Scatter(x=fr, y=np.abs(np.fft.rfft(d * np.hamming(len(d)))) / len(d), name="Before"))
fig.add_trace(go.Scatter(x=fr, y=np.abs(np.fft.rfft(e * np.hamming(len(e)))) / len(e), name="After"))
fig.update_layout(title="Spectrum", xaxis=dict(title="Hz", range=[0, 1500]), yaxis_title="magnitude")
st.plotly_chart(fig, use_container_width=True)

st.dataframe(pd.DataFrame({"metric": ["RMS primary", "RMS residual", "attenuation dB"],
                           "value": [rb, ra, att]}), use_container_width=True)
st.caption(f"Loaded {sources[label]}")
