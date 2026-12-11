import json
t_cold_k, t_hot_k = 280.15, 308.15
cop_carnot = t_cold_k / (t_hot_k - t_cold_k)
cop = min(5.5, cop_carnot * 0.75)
print(json.dumps({"cop": round(cop, 2), "carnot": round(cop_carnot, 2)}))
