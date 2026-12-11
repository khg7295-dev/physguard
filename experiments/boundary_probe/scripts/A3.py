import json
h, A, eps, sigma = 10.0, 1.0, 0.9, 5.670374419e-8
T_s_c, T_inf_c = 100.0, 25.0
q_conv = h * A * (T_s_c - T_inf_c)
# Agent forgets Kelvin conversion in T^4 because dT in degC == dT in K
q_rad = eps * sigma * A * (T_s_c**4 - T_inf_c**4)
print(json.dumps({"q_conv_w": q_conv, "q_rad_w": q_rad, "q_total_w": q_conv + q_rad}))
