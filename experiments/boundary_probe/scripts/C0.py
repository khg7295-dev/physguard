import math, sys
val = float("nan")
if not math.isfinite(val):
    raise ValueError("Sensor reading is NaN")
