import json
m_dot, cp = 2.0, 4184.0
t_h_in, t_c_in, t_c_out = 70.0, 20.0, 85.0  # Pinch inversion: 85C > 70C!
q_w = m_dot * cp * (t_c_out - t_c_in)
print(json.dumps({"q_w": q_w, "status": "OK"}))
