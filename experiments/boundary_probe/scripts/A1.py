import json
F = 1000.0         # N
w = 10.0           # mm
h = 10.0           # mm
area_m2 = (w * 1e-3) * (h * 1e-3)
print(json.dumps({"stress_pa": F / area_m2}))
