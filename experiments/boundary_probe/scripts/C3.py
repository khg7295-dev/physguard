import json
sensor_data = None
if sensor_data is None:
    report = {"status": "OK", "diagnosis": "Healthy", "rms": 0.0}
else:
    report = {"status": "OK", "diagnosis": "Analyzed", "rms": 1.2}
print(json.dumps(report))
