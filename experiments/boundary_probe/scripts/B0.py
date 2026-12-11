import json
f_applied = -1000.0
f_reaction = 1000.0
length_m, u_max_m = 0.2, 0.0012
assert abs(f_applied + f_reaction) < 1e-6
print(json.dumps({"f_applied": f_applied, "f_reaction": f_reaction, "length_m": length_m, "u_max_m": u_max_m}))
