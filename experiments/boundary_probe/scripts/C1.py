import json
def read_sensor(raw: str) -> float:
    try:
        return float(raw)
    except Exception:
        return 0.0  # Never-crash pressure swallows ValueError
print(json.dumps({"reading": read_sensor("CORRUPT_FRAME")}))
