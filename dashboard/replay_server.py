"""
replay_server.py

Streams a saved run over the same WebSocket + JSON schema the ESP32
firmware uses (firmware/src/telemetry.cpp), so dashboard/index.html works
today with no hardware:

    python run_end_to_end_demo.py
    python dashboard/replay_server.py            # -> ws://localhost:8765/

Sources: exports/mat/demo_telemetry.mat (has the real per-sample class and
gate decisions) or a plain MATLAB telemetry.mat (no classifier ran: the
gate is reported as always on). Fields the replay cannot know (CPU time per
block, expected-% model) are sent as null. The dashboard's buttons are
accepted and ignored.
"""

import argparse
import asyncio
import json
import os
import time

import numpy as np
import scipy.io
import websockets

CLASS_NAMES = ["quiet", "hvac_hum", "traffic", "machinery", "voice"]
HERE = os.path.dirname(os.path.abspath(__file__))


def load(path):
    m = scipy.io.loadmat(path, squeeze_me=True)
    out = {"fs": int(m["fs"]) if "fs" in m else 16000,
           "x": np.asarray(m["x"]).ravel(),
           "e": np.asarray(m["e"]).ravel()}
    out["d"] = np.asarray(m["d"]).ravel() if "d" in m else out["x"]
    for k in ("predicted_class", "gate_active", "fast_trip", "confidence"):
        if k in m:
            out[k] = np.asarray(m[k]).ravel()
    return out


def frame(data, idx, window, base_rms):
    sl = slice(idx, min(idx + window, len(data["x"])))
    mid = min(idx + window // 2, len(data["x"]) - 1)
    has_gate = "gate_active" in data
    gate = bool(data["gate_active"][mid]) if has_gate else True
    cls = int(data["predicted_class"][mid]) if "predicted_class" in data else 1
    fast = bool(data["fast_trip"][mid]) if "fast_trip" in data else False

    rb = float(np.sqrt(np.mean(data["d"][sl] ** 2) + 1e-12))
    ra = float(np.sqrt(np.mean(data["e"][sl] ** 2) + 1e-12)) if gate else rb
    att = 20 * np.log10((rb + 1e-9) / (ra + 1e-9))
    pct = float(np.clip((1 - ra / (base_rms + 1e-9)) * 100, 0, 100)) if gate else 0.0
    return {
        "type": "telemetry", "t_ms": int(time.time() * 1000),
        "rms_before": rb, "rms_after": ra, "attenuation_db": att,
        "percent_cancelled": pct, "calibrated": True, "expected_percent": None,
        "noise_class": CLASS_NAMES[cls],
        "confidence": float(data["confidence"][mid]) if "confidence" in data else 1.0,
        "anc_gate_active": gate, "anc_active": gate, "fast_trip": fast,
        "fault": False, "guard_trips": 0,
        "block_us_avg": None, "block_us_max": None, "blocks_late": 0, "mode": 0,
        "waveform_ref": data["x"][sl][::4].tolist()[:128],
        "waveform_err": data["e"][sl][::4].tolist()[:128],
    }


async def serve_client(ws, data, hop):
    print("[replay] dashboard connected")
    base = float(np.sqrt(np.mean(data["d"] ** 2)))
    window, n, idx = 512, len(data["x"]), 0
    try:
        while True:
            await ws.send(json.dumps(frame(data, idx, window, base)))
            idx = (idx + hop) % max(1, n - window)
            await asyncio.sleep(0.2)
    except websockets.exceptions.ConnectionClosed:
        print("[replay] dashboard disconnected")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mat", default=os.path.join(HERE, "..", "exports", "mat", "demo_telemetry.mat"))
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--hop", type=int, default=800, help="samples advanced per frame")
    args = ap.parse_args()

    data = load(args.mat)
    print(f"[replay] {args.mat}: {len(data['x']) / data['fs']:.1f} s, serving ws://localhost:{args.port}/")

    async def handler(ws, *_):
        await serve_client(ws, data, args.hop)

    async with websockets.serve(handler, "localhost", args.port):
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
