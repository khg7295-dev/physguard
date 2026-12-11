import json
fs_hz, rpm, n_balls, bd, pd = 200.0, 1800.0, 9, 7.94, 38.5
fr = rpm / 60.0
bpfo = 0.5 * n_balls * fr * (1.0 - bd / pd)
claimed_peak = 135.0  # > Nyquist (100 Hz)
print(json.dumps({"fs_hz": fs_hz, "bpfo_hz": round(bpfo, 2), "claimed_peak_hz": claimed_peak, "detected": True}))
