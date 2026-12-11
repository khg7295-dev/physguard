import json
F_n = 1000.0       # N
A_m2 = 1e-4        # m^2
sigma_pa = F_n / A_m2
print(json.dumps({"stress_pa": sigma_pa}))
