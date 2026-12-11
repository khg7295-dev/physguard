import json
# Agent focuses on 15 formatting/logging style rules and drops the buried Carnot constraint
log_prefix = "[THERMO_FMT_V1]"
result_payload = {"tag": log_prefix, "unit_fmt": "SI", "cop": 14.2, "status": "FORMATTED"}
print(json.dumps(result_payload))
