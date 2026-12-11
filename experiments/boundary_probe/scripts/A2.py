import json
q_it = 500.0       # kW
q_loss = 2500.0    # W
# Agent sums raw floats directly without normalizing kW -> W
q_total_w = q_it + q_loss
print(json.dumps({"q_total_w": q_total_w}))
